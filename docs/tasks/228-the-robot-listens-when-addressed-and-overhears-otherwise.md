# 228: the robot listens when addressed, and overhears otherwise

Box: **gx10-2** builds (the brain's turn gates, the decision engine's consumers,
the presence greeting and `perform`'s reply window, the console badge);
**gx10-1** takes the publish and the live reads. Author: the planning session,
2026-10-18 23:0xZ, from the proposal at
`docs/architecture/proposals/addressing-state.md` and Ryan's ruling on it
(RYAN-DECISIONS 94, verbatim: "Agree with your design. The engaged band, a 20
second reply window instead of 12, yes to "robot" as a wake word along with its
name and variations, no name opener on at first, and yes a hard dismissal should
withraw it's bids for 15 minutes"). Serves **`docs/architecture/personality.md`
section 2.5** (hearing: overheard speech never answered unless the robot is
addressed), **section 3.2** (openness: engaged is the state in which it listens
without its name) and **section 3.3** (answering; a dismissal), and section 14's
rule. The proposal's text moves into those sections at the landing, written by
the planning session. Third person throughout.

## What exists (read in the tree, origin 3fee7678; re-read in step 0)

The three turn gates (`brain/turn/gates.py`), presence, rest and FLOOR, DEFAULT
to SHADOW in code; on the live robot `BRAIN_GATE_REST=enforce` (brain.env, the
child's environ, and `modes` on 507 of 507 gate rows: presence shadow, rest
enforce, floor shadow; corrected 2026-10-22 from 'all in SHADOW', which was
true of the defaults and false of the robot), and the rest gate refused 5 of his
voice turns in the week to 2026-10-22 (`rest:stir`, 'resting, no wake name').
The presence and floor gates log their verdict and admit everything. The floor gate is
RRRobot's turn-taking floor: a NAME BYPASS (the robot's name clears any bar; the
list is `wake_names` plus the transcription aliases, word-boundary,
case-insensitive, `GateConfig.all_names`), a SOLO BYPASS (`n_present <= 1` means
respond), an ENGAGEMENT decay (`E = exp(-dt/25 s)` while the speaker is the last
person the robot answered), gaze-at-robot evidence, a busyness bar, and a Tier B
classifier verdict with a 1 s fail-open deadline. The decision engine's
ADDRESSED question (`brain/decision/questions.py`: robot, room, another person,
self; `DEFAULT_MIN_P` 0.9; one-sided, `ADDRESSED_SUPPRESSING`) classifies in
shadow and reaches no gate. `turns.source = 'overheard'` stores speech with no
run (`engine.overheard`). `TOLD_SILENT_RE` (`mind.route`, applied by the mind
loop's `capture_told_silent`) stamps a global `told_silent_at` the social gate
consumes as a damper. The focus level F (3.1) decides the head; after 227 only
his turns and held looks raise it, and the engaged band is F at or above
`FOCUS_FOLLOW_F` 0.6. The console mute is the microphone off, brain-side.

## The state

`state.social.addressing`, one per room, three values, a `social.addressing`
ledger row on every transition (`from`, `to`, `reason`, `who`, the utterance's
LENGTH only, never text), declared in `row_keys`.

**CLOSED.** Speech is stored as `overheard` and never answered. Opened by:
1. the name: `reachy`, `robot`, and `all_names`' aliases, on a word boundary
   (`robotic` must not hit, the `preachy` rule); the utterance that carried it is
   answered, and the state is OPEN with that speaker;
2. an arrival (the presence path's greeting, 210's arrival wake): the robot
   greets and the state is OPENING with that person;
3. a touch or a console action (the existing wake paths): OPEN with the person
   present, or OPENING if the robot speaks first;
4. **the no-name opener, ON (his word):** an utterance the decision engine
   calls addressed to the robot at or above its floor WITH the speaker's gaze on
   the robot inside the floor gate's 4 s gaze window: OPEN with that speaker;
   counted separately so its false-open rate is known from day one.
The SOLO BYPASS IS REMOVED.

**OPEN** with one person. Every utterance from that person is answered without
the name, through the ordinary turn engine. A second person's utterance is
answered only if it carries the name or the decision engine calls it addressed
to the robot; otherwise overheard. An utterance the engine calls addressed to
another person at or above its floor is overheard even from the open person
(the one-sided rule: the engine suppresses, never opens, except through opener
4's conjunction with gaze). OPEN ends on the first of:
- **decay**: the head's engaged band ends, F below `FOCUS_FOLLOW_F` (his word:
  the engaged band; after 227 about five minutes from the last exchange, one
  knob, `FOCUS_FOLLOW_CROSS_S`); the state READS F and writes nothing to it;
- **a dismissal**: `TOLD_SILENT_RE`'s phrases ("not now", "I'm busy", "quiet",
  "stop", "later" and the rest; the worker reads the list and adds his two
  examples if absent) or the engine's RESPONSE question reading his reply as a
  refusal: CLOSED at once, AND the robot's bids to that person are withdrawn for
  15 minutes (his word; the `withdrawn` openness and its cooldown, or the
  told-silent damper's window set to 900 s, whichever the worker finds is the
  one owner, never both);
- **departure**: the open person's `person.leave`;
- **the mute**: the hard override, unchanged.

**OPENING** with one person, after the robot speaks first (a greeting on an
arrival, a remark, a question from `perform`), for a reply window of **20 s**
(his word): that person's utterance without the name is heard; a reply (not a
dismissal) makes it OPEN; a dismissal makes it CLOSED at once with the 15-minute
withdrawal and the receptivity posterior's mark; silence to the window's end
makes it CLOSED quietly and counts as "ignored" for the same posterior. A
robot-initiated utterance while already OPEN changes nothing.

## Steps

0. **Re-read every premise above against the tree**: the gates and their modes
   and knobs (`GateConfig`, `from_env`), the floor gate's bypasses and its
   `observe()` path, `engine.overheard` and where a dropped turn is recorded
   (`ledger source='gateway'`), the ADDRESSED and RESPONSE questions and their
   floors, `TOLD_SILENT_RE` and `capture_told_silent`, the `withdrawn` openness
   and its cooldown, `FOCUS_FOLLOW_F` and how the moment publishes the engaged
   band, the presence greeting's site and `perform`'s, and the console's
   status surface. Record any line that does not reproduce. And gx10-1's
   census by message: overheard rows per day for the last week, the floor
   gate's shadow verdicts by kind for the same week (what enforcement WOULD
   have done), and how often the name appears in his turns, so the landing's
   first week can be compared.

1. **The state machine, in the floor gate's place, in ENFORCE for `voice`.** The
   state, its transitions and their reasons as one module with no model call in
   it; the floor gate's name bypass becomes opener 1 with `robot` added to
   `wake_names`; the solo bypass removed; a `voice` turn admitted iff the state
   says so, else stored as `overheard` with the gate trace naming the state and
   the reason. The state is persisted (`state.social.addressing`) and restored
   at boot as CLOSED (a restart never resumes a conversation), published on
   `/health.social` and as a console badge with the overheard count since the
   last open. Every transition writes its row.

2. **The engine's two one-sided consumers.** In OPEN, the ADDRESSED verdict at
   or above its floor suppresses an utterance addressed to another person (and
   admits a second person's utterance addressed to the robot); in OPEN and
   OPENING, the RESPONSE verdict reads a dismissal beside `TOLD_SILENT_RE`.
   Both fail open to the state's own answer and write their rows; the decision
   engine's shadow rows continue so the agreement rate is measurable.

3. **Opener 4, the no-name opener, ON**: ADDRESSED at or above its floor AND
   gaze on the robot inside the gaze window, from CLOSED; counted by its own
   reason so a week's false opens are one query.

4. **The reply window** at the two sites the robot speaks first (the presence
   greeting; `perform`'s words), 20 s from the end of the robot's speech
   (`speech_outcome`, not the terminal), with the posterior's mark on refusal and
   on silence (the existing receptivity learning on delivered acts; the worker
   names the field).

5. **Tests.** The state machine driven through every transition from
   writer-built rows (the name in each spelling and the `robotic` non-hit, the
   arrival, the touch, opener 4 with and without gaze, the decay by F read from
   the moment, each dismissal phrase and the engine's refusal, the departure,
   the mute, the reply inside and the silence past the 20 s window, a second
   person's speech in OPEN with each verdict), the row per transition, the
   restart-to-CLOSED, and by reverse-apply the pre-fix gate admitting an
   overheard utterance in the solo room (the live behaviour his ask is about).
   The floor gate's existing tests move to the state or are retired by name.

6. **The publish read** (gx10-1): the first day's transition rows by reason
   (opens by name, arrival, touch, opener 4; closes by decay, dismissal,
   departure, mute, silence), the overheard count while CLOSED against the
   week before, opener 4's false-open count, and Ryan's word on whether he
   stopped touching the mute, which is his and goes to RYAN-DECISIONS 94.

## Acceptance

Results 228 with step 0's premises and census, steps 1 to 5 landed with the
reverse-apply red and the transition tests, the publish read, and the 2.5, 3.2
and 3.3 audit rows moved in the same push as the code (the planning session
writes the three sections' prose at the landing from the proposal). One receipt
(LIGHT unless the span says FULL), announced to gx10-1 with its tree and due
time. Report once at done. Order on gx10-2: 224, 226, 228, 222, 223, 207, 199,
results 205's open section.

DEFERRED TO THE NEXT SESSION 2026-10-20 04:08Z (ruled on gx10-2's ask): step 0's census (overheard rows per day, the floor gate's shadow verdicts by kind over the week, his name's frequency in his turns) and step 6's publish read are gx10-1's, and that box has stopped under Ryan's order; 228 removes the solo bypass (`gates.py:251`, `:672`, `:747-748`, `FloorScore.solo` at `:1261`; `engine.py:532-533`'s reason: the floor gate must never mute a one-on-one chat over a dead perception file) and puts the floor gate into ENFORCE for voice, the one change on the queue whose wrong landing makes the robot deaf to him, so it lands measured or not at all. Step 0's tree half verified by gx10-2 (the three gates default to `shadow`; `GateConfig.all_names` at `:420-427`; nothing failed to reproduce). The no-name opener (item 4) is ON at first, ruled from the question Ryan answered. Order next session: gx10-1's census first, then gx10-2 builds, gx10-1 publishes and reads.

AMENDED 2026-10-22 08:32Z (the planning session, on gx10-1's census-in-progress corrections): (a) the floor gate's verdict rows carry NO `$.event` key; they are `source='gateway'` with `$.kind='gate'` (581 rows in the eight days to 2026-10-22; keys gate, kind, modes, ms, reason, trace[], trigger, session_id; admit true 576 / false 5), so a census of `$.event` drops them into a NULL bucket and reads as no such rows; step 0 and every later read census them by `$.kind`. (b) `turns.source='overheard'` is 0 rows in the same eight days and that is structural (the gates are in shadow), not a measurement of overhearing. (c) The live name list is `DEFAULT_WAKE_NAMES = ("Reggie", "Reachy")` plus the seeded aliases, with no env override: this brief's prose says `reachy`, `robot` and the aliases and never names Reggie, which IS live, while `robot` is not in the list until step 1 adds it. Opener 1 is the live list plus `robot`, and the test's fixtures carry Reggie.

CORRECTED AND AMENDED 2026-10-22 08:45Z (the planning session, on gx10-1's census, results 228's census part, cf31e52a). (1) Amendment (b) above was WRONG in its reason: the `overheard` zero is not because the gates are in shadow (the rest gate is live in enforce, see 'What exists'); it is structural because NOTHING IN THE LIVE SYSTEM CAN WRITE THE ROW: one writer (`engine.py:1480-1507`), one caller (`body/server.py:594-607`), no production emitter (`body/frames.py:215`'s `chat_overheard()` has no caller in `body/src`; the only senders are `bench/08`), and a gate DROP (`engine.py:775-787`) writes a `turn_dropped` ledger row and stores no `turns` row. So step 1's 'else stored as `overheard`' is NEW BEHAVIOUR, not a re-pointing, and is built and tested as such. The 16 historical `overheard` rows (2026-09-13 to 15) are `bench/08`'s. (2) Amendment (a)'s key list is eleven keys, not eight (`$.rest` an object with `w` and `resting`, on 507 of 507; `speaker` on 455); 581 was a `[2026-10-14, now)` bound and the census window `[2026-10-15, 2026-10-22)` holds 507, both against 4,503 all time. (3) The `turns.source` CHECK declares seven values (NULL, voice, web, overheard, social, presence, iv_proposal, iv_proposal_deliver); `presence`, `iv_proposal` and `iv_proposal_deliver` are declared by the schema and unnamed by the ruled classification, so every population filter in this brief names them. (4) CENSUS FIGURES (queries in results 228): floor gate ran on 502 of 507 rows, would have refused 1 of 502 in enforce (0.20 percent); the PRESENCE gate would have refused 52 of 507 (10.3 percent), fifty times more and untouched by this brief, sized now so any future enforce of it is sized before it is taken; 488 of 502 (97.2 percent) cleared on the SOLO BYPASS this brief removes; the name in his turns 11 of 492 (2.2 percent), all `reachy`, seven of eight names never spoken; `\brobot\b` 48 of 492 (9.8 percent), either 59 (12.0 percent), so opener 1's `robot` is a 5.4x widening (a sizing figure, not a false-open count: all 492 were answered). (5) TWO REQUIREMENTS ON STEP 1 FROM THE CENSUS: (a) the in-flight exemption covers a brain-side MERGE, not only a `supersedes_run_id` continuation: the week's one floor would-drop is the continuation fragment of an utterance he addressed by name 1.8 s earlier (`floor:name` 03:48:36.760Z, `turn_cut` 37.897Z, `floor:shadow:margin:ambient` 38.574Z, `turn_merged` 38.575Z); `gates.py:2138-2140` tests `turn.supersedes_run_id`, which `_merge_locked` sets AFTER the gate runs, so `floor:continuation` is 0 against 80 merges; the state machine fixes this by construction and its test drives exactly this sequence. (b) Opener 1 writes its TOKEN on the row (name against `robot`), as opener 4 already must, because `robot` is ordinary English in his speech and the name is not. (6) STEP 6 CANNOT HAVE A BEFORE-DISTRIBUTION FOR THE SOLO TURNS: `Ruling.detail` (A, theta, margin, n_present, n_speakers, E, gaze, classifier; `gates.py:2157-2166`) is built and not persisted (`_record`, `:2377-2413`, writes kind, session_id, speaker, trigger, admit, gate, reason, trace, modes, rest, ms), so step 1 persists the detail on the gate row (both `row_keys`), and step 6's comparison is against the gates' own would-drop counts (floor 1, presence 52 of 507), never against an `overheard` count whose left-hand side is a structural zero for every week since 2026-09-15.

AMENDED 2026-10-22 12:07Z (the planning session, on gx10-2's step 0 tree half). (a) The dismissal list in this brief ('not now', 'I'm busy', 'quiet', 'stop', 'later') was written as if it existed; the live `TOLD_SILENT_RE` is seven phrases ('be quiet', 'not now', 'shut up', 'hush', 'quiet down', 'leave me alone', 'stop talking') and only 'not now' is on both. 228 builds on the live seven; widening is RYAN-DECISIONS 98. (b) The 15-minute withdrawal's owner is `Moment.withdraw(who, for_s=900)` (`moment.py:1445`, per person, no production caller today, so the `withdrawn` openness was unreachable before this landing, recorded as such); the told-silent damper stays what it is (a GLOBAL scalar with a half-life, `decide.py:622`), never the owner of a per-person window. (c) Removing the solo bypass CONSUMES the roster's freshness word (`gates.py:576`, `fresh` / `stale` / `no-row` / `no-ts`): the bypass's input `int(getattr(seen, 'n_present', 1) or 1)` (`engine.py:954`, `:1094`, `:5140`) fails OPEN to one person, which is why a dead perception never muted the robot; the state machine treats an unreadable roster as 'cannot tell' and admits, never infers a crowd from a missing file, with that arm tested by name. (d) `engine.py:532-533`, cited here and in three code comments (`why.py:245`, `gates.py:672`, `:747`) as the bypass's reason, is a signature's defaults; the three comments are re-pointed at the pinned thing in this landing. (e) 'no env override' for the wake names was false: `gates.py:439` reads `BRAIN_WAKE_NAMES`; the defaults are Reggie and Reachy, the live list is gx10-1's to read from the child's environ (that one name), and the fixtures assume neither.

STEP 0 DONE 2026-10-22 13:50Z (gx10-2; the last four premises). (f) The engaged band reproduces (`openness_for`, `moment.py:457`; `best_band` on the row since 242); no new publication. (g) The presence greeting is `presence.turn_for` (`presence.py:859-872`, `trigger=PRESENCE_TRIGGER`, `via=None`), so its turn carries `turns.source` NULL: the state machine never reads a turn's source to recognise its own greeting, and OPENING's `who` comes from the wake's `arrival:<name>`, never the turn row (tested by name). (h) `perform` holds the reply as `said` with `delivered` the run's outcome (`perform.py:248`), the hook for 'the robot spoke first'; no new instrument. (i) THE CONSOLE HAS NO SOCIAL SURFACE: `/health.social` is real (`app.py:6176`), but the console tree's `overview_views.STATE_KEYS` is a key WHITELIST (room_now, mute, rest, body_pose, nine `mind.*` keys) and `LEDGER_SOURCE` is `perception` alone, so this brief's 'console badge' had nothing to attach to and `state.social.addressing` is invisible to the route until its key is added; step 1 adds the key and the badge in one landing with an arm asserting the row reaches the ROUTE's answer, not only the store (the whitelist family).

STEP 1 DONE 2026-10-22 15:08Z (gx10-2; on origin d7cd75a9, tree 1d87e39b; gates228 LIGHT green, 9,841 plus 14). The addressing STATE decides a voice turn in the floor gate's place, in ENFORCE (`addressing_mode` defaults to enforce, the way back `BRAIN_GATE_ADDRESSING=shadow`, pinned with both values and the typo case; the planning session confirms the default: a shadow addressing gate would land 228 as a no-op); CLOSED overhears and stores `turns.source='overheard'`; opener 1 is the live wake list plus `robot` with the matched token on the row; opener 2 takes its person from the wake; opener 3 is the touch (OPEN) or the console going first (OPENING); the solo bypass decides nothing, the state reading `room_age`'s four-state word and admitting an unreadable roster as `cannot_tell:<cause>`; `Moment.withdraw(who, for_s=900)` has its first production caller; every transition writes one `social.addressing` row with the utterance's LENGTH; the gate row persists the floor's detail. Steps 2 to 4 NOT built, recorded as untested rules (opener 4 declared and unreachable until step 3, pinned by an arm; `spoke_at` and `REPLY_WINDOW_S` without a caller until step 4). Deviation (results 228's 3.2 part): the row vocabulary is declared in `social/rows.py` with every other `social.*` row, the swallow site in `brain/row_keys.py`. Audit rows 2.5, 3.2 and 3.3 moved, in the tree not yet live; the publish is gx10-1's after 251 and 243. The dismissal list is the live seven (RYAN-DECISIONS 98 open).

RULED 2026-10-22 17:03Z (Ryan, RYAN-DECISIONS 98): "I'm busy" joins the dismissal list, and the phrase match becomes a CANDIDATE confirmed by the decision engine before the 15-minute withdrawal is taken (brief 253, gx10-2, after 244). 228 step 1's regex-only withdrawal stands until 253 lands.

RULED 2026-10-22 17:15Z (Ryan): the dismissal withdrawal is 30 minutes, not 15; the 900 s landed in step 1 becomes 1,800 s in 253's landing.

RULED 2026-10-22 22:07Z (the planning session, on gx10-1's step 6 read, results 228's part 6, 97a65664): STEP 1 IS UNFINISHED, and the rest of it is **step 1b, gx10-2, after 255 step 1's receipt lands and before 254**. The state machine landed with four of its five transition functions called by tests only: `git grep -nE '\.addressing\s*='` over the four src dirs on origin returns `gates.py:1893` (the constructor's CLOSED) and `:2616` (after `step_voice`, the one production caller, `:2596`), so once OPEN the state returns to CLOSED on a dismissal phrase or a restart and on nothing else, and the one measured exposure is a 2 h 45 m hard mute the state held OPEN through (results 228's 6.1 part). Step 1b wires the three missing producers in production, each caller named in results 228 by file and function and read from the event that drives it: `step_arrival` from the social layer's person arrival and departure (opener 2 and the departure close; 132 `person.enter` and 89 `person.leave` in the window gave them their chances and both fired 0), `step_robot_spoke` from the point where the robot's own reply finishes (the reply window's producer, which step 4 will consume), `step_tick` from the brain's tick (the timeouts). `step_wake` is read for whether a producer exists outside the voice path (touch and console are opener 3) and wired or recorded unreachable with the reason. Each wiring's test drives the CALLER with the event, not the step function (a 550-green suite drove all four functions and missed the hole). In the same slice, the three publish-surface faults of results 228's 6.5 part (gx10-1 sent them to gx10-2): `since` is a monotonic stamp under a name that reads as an age; `window_left_s` mixes `time.time()` on the health surface with the gate's monotonic clock and publishes 0.0 with 20 s left, its only pin on the None branch; the published `wake_names` omits the seeded ASR aliases and `robot`. Serves section 3.3; the 3.3 row's text names what step 1b adds; receipt by the classifier. gx10-1 re-reads step 6 after step 1b is live (results 228's 6.7 part holds what it owes).

ADDED TO STEP 1b 2026-10-22 22:13Z (gx10-1 and gx10-2, after the ruling): `from_row` (`addressing.py`, no caller in any src dir) rebuilds the state from the persisted row, which survives a reboot and carries no boot id, so a persisted `since` is a monotonic stamp from a previous boot and the console's non-negative age helper would render it as a plausible age; the guard is `from_row` ignoring the persisted `since` and taking its own `now`, tested across a simulated reboot (a row written under one monotonic base, read under another).

RULED 2026-10-23 02:13Z (the planning session, on gx10-1's 02:09Z read): THE GATE GOES BACK TO SHADOW until step 3 (opener 4) lands. Since the 00:04Z publish 11 of Ryan's 21 utterances were refused as `overheard`, eight in 29 seconds at 00:54Z with nothing answering, one speaker label throughout. It is the design: openers 1 to 3 admit a turn only after a name, an arrival or the robot's own reply, and results 228's 1.3 part measured his turns carrying a name in 11 of 492 (2.2%), `robot` in 48 (9.8%), either in 59 of 492 (12.0%); the census predicted the refusal rate and the planning session put the gate in ENFORCE at step 1's publish without multiplying it through. Two routes in parallel: gx10-2 changes the code default at `gates.py`'s `addressing_mode=_mode(get("BRAIN_GATE_ADDRESSING"), MODE_ENFORCE)` to `MODE_SHADOW` with a pin and a comment citing this ruling and the census (its own slice, ahead of everything); Ryan's one-line append (RYAN-DECISIONS 101) is the fast path; gx10-1 publishes whichever arrives first with the knob read from the child's environ. ENFORCE returns only with step 3 and a read showing the admitted share of his turns, not before. Good in the same read: 1b's producers are running (44 transition rows across seven reasons) and 256 step 3a's `tool_call` rows exist (2 of 2).

WITHDRAWN 2026-10-23 02:20Z: the ruling above is reversed on Ryan's word (verbatim: "most or all of those utturances were overheard"; "I was not in the room, the robot did not see a person in view, and none of those recent turns were from me"). The eleven refused rows were speech from no person present; the gate refusing them is the brief working as designed, a POSITIVE result. The gate STAYS IN ENFORCE; gx10-2's default change is stopped and not pushed; decision 101 is withdrawn. gx10-1's step 6 read labels those rows by his word, reads them beside `person.enter`/`in_view` over the same window with the query, and records the inference from timing ("a person repeating himself"; "he was speaking 37 minutes ago"; "one person in the room" from a speaker label) as the fault: a presence claim cites `person.enter` or is not made, and who spoke is his word. The 12% census stands as context for step 3, not as a fault. The FULL window (the `four_gates.sh` header change plus 243's arm) is ruled in again.
