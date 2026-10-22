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

The three turn gates (`brain/turn/gates.py`), presence, rest and FLOOR, all in
SHADOW: they log their verdict and admit everything. The floor gate is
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
