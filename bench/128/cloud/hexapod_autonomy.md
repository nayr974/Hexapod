# What is built to make the robot act without a person's turn

Read-only survey of /home/user/Hexapod at the working tree on 2026-09-30.
Sources: code (file:line), deploy/*.example and *.service (NOT the live
gitignored env files, which were not read), docs/results/*.md,
docs/RYAN-DECISIONS.md. No database, log, or environ was read. Every "live
value" below is either a results-file quote or explicitly marked as unknown.

Owner's question: "One of the goals for this project was complex emergent
behaviour, but to date the robot has not taken any autonomous actions. What
systems are built that should drive autonomous behavior?"

Short correction of the premise, from the record: the robot HAS acted without
a turn, in three reflex forms (arrival greetings, face-following gaze, falling
asleep). What has essentially never fired is the DELIBERATIVE path, the inner
voice that decides by itself to say something. One such delivery is on the
record in live service (results 106), plus one bench demonstration (results 14
D.9.8).

---

## 0. The one path every "mind" output must take to reach a speaker

Actuator side (works): any run on session `reachy` whose reply streams
`assistant_delta` is spoken, whatever its trigger.
- `body/src/body/shell/audio.py:3764-3778` `_on_assistant_delta` attaches the
  speech socket (`begin_speech`) on the first delta of ANY run; `:2966-2973`
  "A reply this body did not ask for ... Attach anyway".
- `brain/src/brain/gateway_voice/session.py:1778-1800` `attach_driven`: "a
  brain with no run watcher cannot speak a run it did not submit" -- i.e. with
  a watcher it can.
- `[EMOTION:x]` / `[LOOK:x]` tags in that reply become `emotion` / `look_at`
  frames (`brain/src/brain/body/emotion.py:1-20`, `look.py`), so a
  non-voice run moves the head and face too.
- Web-only frames (`inner_voice`, `iv_proposal`) never reach the robot
  (`brain/src/brain/body/hub.py:18-20`), so the proposer's own thinking is
  silent by design; only the delivery turn speaks.

So the question is only: what submits a turn on `reachy` with no human in it?
Admission priorities (`brain/src/brain/turn/states.py:71-80`): voice/web 100,
inner_voice/iv_proposal 40, presence 30, proactive/ritual 20,
iv_proposal_deliver 15. Producers exist for `presence`, `iv_proposal`,
`iv_proposal_deliver`. **No producer exists for `proactive`, `ritual`, or
`inner_voice`** (grep of brain/src and mind/src: only the table entries and
`body/frames.py:141` `wake(kind="proactive")` builder).

---

## 1. Mechanisms

### 1.1 The inner voice (appraise -> route -> propose -> spool -> push -> deliver)

**Meant to do.** The "slow mind": every 10 s, if someone is present, build a
brief of the robot's situation, ask the model for a JSON appraisal
(`salience, drive, impulse, suggest in {hold, feel, note, act}`), run the route
pressure formula, and on `act` have the robot compose and then say something
unprompted (`brain/src/brain/mind_loop/__init__.py:1-19`,
`loop.py:1-60`; REWRITE-PLAN 6.4 "The inner-voice daemon becomes a scheduler
job at 10 s with a brief-key dedupe").

**Path, read end to end.**
1. `mind_appraise` every 10 s (`loop.py:1073-1079`) -> `tick_appraise`
   (`loop.py:417`).
   - held while the robot speaks (`:424-432`);
   - presence gate `residents.present_now` (`residents.py:121-148`): reads
     `state.room_now`; ABSENT if row older than `ROOM_FRESH_S` 360 s
     (`:107,137`), `camera_ok` False, or people and unknowns both 0;
     on absent returns without a model call (`loop.py:431-440`);
   - brief built (`brief.py:510`) and hashed; **if the brief key is unchanged
     since the last tick, no model call** (`loop.py:445-450`);
   - one Tier A call `appraise(...)` (`loop.py:462`).
2. Route: `route_effects.context_for` (`route_effects.py:208-250`) then
   `route_engine.tick` via `route_effects.resolve` (`:253-289`), formula in
   `mind/src/mind/route.py:478-570`:
   `drive_net = bid + pressure - dampers`, `act_p = act_mult*(1+gains)*max(0,drive_net)`,
   `ready = act_p >= ESCALATE_PRESSURE (14)`; an `act` suggestion bids
   `ACT_BID` 16 (`route.py:68-69,524`). Dampers (`route.py:256-296`):
   recency up to 40 for 600 s after an act, **quiet hours 22 (23:00-08:00
   America/Vancouver, `mind/common.py:39,45-46`) unless addressed**,
   told-silent up to 26 (600 s half-life, set by "be quiet/not now/shut up",
   `route_effects.py:423`), conversing 20 within 10 s of a turn on the
   connection lane, resting up to 22 by rest depth. Hard gates (vetoes):
   deep night 02-06 local, live call, private moment (`route.py:419-438`).
   Arithmetic consequence: a bare `act` bid (16) with no accumulated pressure
   survives only if total dampers are under 2; any quiet-hours tick, any
   told-silent in the last ~20 min, or rest depth above ~0.1 turns it into
   `note`. A `note` escalates to `act` only when accumulated pressure for that
   drive alone reaches 14 (pressure cap 20, half-life 300 s, `route.py:61-66`).
3. On tier `act`: writes `state.mind.pending_wake` and arms `mind_propose`
   (`loop.py:537-560`).
4. `run_propose` (`loop.py:563-625`): `engine.submit` of a
   `Turn(trigger="iv_proposal", session_id="reachy-iv", read_only=True)`
   (`deliver.py:620-655`); waits for its terminal; parses a PROPOSE line;
   spools it into one of three rows (`deliver.py:70-75`): `moment` TTL 45 s,
   `reflective` TTL 1800 s, `ritual` TTL 900 s. A proposer reply with no
   PROPOSE line spools nothing.
5. `mind_residents` every 10 s (`loop.py:326-410`) checks
   `residents.idle_push_due` (`residents.py:640-671`): cooldown 30 s,
   storm guard 300 s per signature; `moment` pushes only after a 25 s lull
   since the last turn on `reachy`; `reflective` only after 120 s silence
   (`:94-96, 629-637`). Due -> arms `mind_deliver` (`loop.py:401`).
6. `run_deliver` (`loop.py:627-681`): picks a row (`deliver.pick`), submits
   `Turn(trigger="iv_proposal_deliver", session_id="reachy")` at priority 15
   (`deliver.py:657-670`) -> spoken by the path in section 0. BUSY-dropped
   if anything else is active; consumed only on a committed terminal.

**The path is complete in code. It reaches the speaker.** Where it ends
without action in practice is step 1-2 (see evidence).

**Gates and defaults.**
| knob | code default | deploy/brain.env.example |
|---|---|---|
| `BRAIN_MIND_LOOP` | True (`loop.py:117`) | `=1` (:1052) |
| `BRAIN_MIND_YIELD` | True (`:139`) | `=1` (:1094) |
| `BRAIN_MIND_APPRAISER_TIER/PRIORITY/TIMEOUT_S` | a / 1 / 10 s (`:170-174`) | commented (:1057-1059) |
| `BRAIN_MIND_CURIOSITY_CREATE` | False (`:124`) | `=0` (:1071) |
| `BRAIN_MIND_TASTE_VERDICTS` | False (`:133`) | `=0` (:1076) |
| `BRAIN_MIND_INTENT` | True (`:128`) | `=1` (:1066) |
Not knobs but structural gates: presence (`state.room_now` fresh and
non-empty), brief-key dedupe, speech hold, quiet hours, told-silent, rest
depth, deep-night veto, the appraiser prompt's own instruction that act is
"the rare, EARNED wake" (`prompts/appraiser.md:57-62`, HARD NEGATIVES).

**The brief is mostly empty.** `brief.py:444-472` lists 27 sections; **14
return nothing** (`_absent`, `:436-438`): OBJECTS, RECALL, OVERHEARD, SCENE,
HAPPENING, CONNECT, DIRECTED-AT-ME, OPPORTUNITY, INTENTION, PERSON-STATE,
WINDOW, PREDICTION, GOAL, RHYTHM I'VE LEARNED. Its docstring (`:22-31`) still
says "Perception is Phase 4 ... have no producer", although perception has
been live since task 31-33 and now writes objects, scene events (SEV), gist
and person rows. So the appraiser sees NOW / RESTING / RECENT / HEARD / ME /
WANTING / EXPECTED / ON MY MIND / ALREADY FELT / KINDS / HOOKS / BACKDROP /
TIME, nothing about what is happening in the room, and a static-looking brief
is deduped away without a model call.

**Evidence it fired.**
- Bench, 2026-09-07: results 14 D.9.8 (`14-mind-slice-1.md:1925-1937`) forced
  a delivery: "`/health.mind` after: `proposals_delivered: 2,
  proposals_consumed: 1` ... **The robot spoke both halves**".
- Live hour, results 14 F.3.4 (`:3855-3866`): "the route's verdicts were
  **`hold` 16, `note` 7, `feel` 3, `act` 0** ... Act pressure over the hour:
  first 3.263, p50 3.860, max 9.205".
- Results 14 (`:1688-1692`): "`proposals_made` was 0 in every arm -- the
  appraiser's verdicts were `hold`, `note` and `feel`, never an act".
- Results 18 (`18-mind-slice-2.md:2604-2606`): overnight
  "`{"ticks": 1322, "absent": 1322, "held": 0, "appraised": 0, "acts": 0,
  "proposals_made": 0, ...}`".
- Results 68 (`68-engine-memory-growth.md:539-542`): gateway consumers since
  2026-09-23T01:00Z "`appraiser|a|1`" (one appraiser call in that window).
- Results 106 (`106-sev-describe-cost-and-visibility.md:494`): over a day,
  "gateway Tier A rows ... **840** (warm 636, appraiser 119, ...)" -- 119
  appraisals out of 8,640 possible 10 s ticks.
- Results 106 (`:760-762`, `:911`, `:1159`): in the SEV era (from
  2026-09-19T05:35Z) the non-voice runs were 70, "67 of the 70 such runs ...
  `trigger='presence'`; one is `iv_proposal_deliver`". **One live inner-voice
  delivery on record.**

### 1.2 Presence wakes (arrival greeting, stranger dwell)

**Meant to do.** When perception decides someone arrived (a known person
after >= 300 s away, `perception/people.py:167` `REGREET_AFTER_SECONDS`, or
an unknown dwelling 20 s, `perception/persons.py:231` `ANON_WAKE_DWELL_S`),
the robot speaks first (`brain/src/brain/mind_loop/presence.py:1-70`).

**Path.** Perception appends a `ledger` row `event='wake'`
(`perception/room.py:425-458` `LedgerWakeSink`; its `delivered:false` is by
design). `mind_presence` every 10 s (`loop.py:1092-1098`) ->
`tick_presence` (`loop.py:693-853`): reads rows past its cursor, drops rows
older than `MAX_AGE_S` 120 s (`presence.py:58`), and for one wake per tick
`engine.submit(presence.turn_for(...))` with `trigger="presence"`, priority 30
(`loop.py:818-820`). The gate stack admits it as `gates:not-voice` and, with
rest not off, wakes the rest scalar first so the awake pose precedes the
greeting (`turn/gates.py:1398-1403`). Reply spoken per section 0.
**Reaches the actuator: yes.**

**Gates.** `BRAIN_MIND_PRESENCE_WAKES`, **code default False**
(`loop.py:140-152`), "Off in code, and it is meant to be"; **absent from
deploy/brain.env.example** (only mentioned in `docs/contracts/store.md:543`).
Off, the job reads and reports but never submits and never advances the
cursor (`loop.py:758-770`). Also needs `BRAIN_MIND_LOOP` on, the speech hold
released, and perception's tick running with a working camera.

**Evidence.** Fires, repeatedly, when armed in the live env:
- Results 31 (`31-head-perception-slice-1.md:2634-2643`), 2026-09-12:
  "`BRAIN_MIND_PRESENCE_WAKES=1` ... wake MINTED unknown:e6aefe:dwell ...
  wake_delivered spoke:true" and the robot greeted.
- Results 35 (`35-arrival-floors-and-the-table.md:1751`): "the all-time census
  to **81 wakes and 73 `wake_delivered` rows with `spoke=1`**" (as of
  2026-09-25 17:2xZ); last recorded spoken arrival 2026-09-25T16:40:03Z
  (`:1480`; results 108:483).
- Results 33 (`33-perception-enabled.md:655-668`): the consumer was wedged
  2026-09-12T19:20Z to task 35 Part F (25 h, "19 rows, every one
  `delivered: 0`").
- Nothing in results after 2026-09-25 17:20Z. The microphone was muted
  2026-09-25 18:19Z to 2026-09-28 (RYAN-DECISIONS item 6), the Pi had no app
  from 2026-09-28 04:52Z (item 18), a phantom tap muted it again 12:20Z
  (item 21), and all dev work stood down 2026-09-28 19:5xZ (RYAN-DECISIONS
  header). Whether the live env still carries `=1` is not knowable from the
  repo (gitignored env not read); the handoff records it disarmed once
  (`HANDOFF-PLANNING-SESSION.md:12697`) and later rows show it re-armed.

### 1.3 Reflective faculties (loom, reverie, preoccupation, predict, replay, belief)

**Meant to do.** Background "thinking" on Tier B: loom and reverie find
connections and "arm" curiosities; preoccupation keeps live concerns;
predict forecasts the next 15 min (`brain/src/brain/mind_loop/reflective.py:1-58`).
Docstring: they "have since earned arm-and-fire voice paths" (`:51`).

**Path.** None has a turn of its own. Their products are `state`/`ledger`
rows that the appraiser's brief may render: HOOKS (top curiosity,
`brief.py:384`), ON MY MIND (preoccupation, `:400`). The "fire" is
`loom.fired` (`mind/src/mind/loom.py:239-252`): "The producer is the propose
path (an `act` whose carrier is this arm)". **They reach the robot only
through 1.1's `act`.** Predict's OPPORTUNITY/PREDICTION sections are
`_absent` in the brief (`brief.py:456,463`), so its output reaches nothing.

**Gates.** `reflective.py:14-24` table: predict on, loom on, reverie on,
replay OFF, preoccupation on, belief OFF; env example matches
(`deploy/brain.env.example:1189-1240`: PREDICT=1, LOOM=1, REVERIE=1,
REPLAY=0, PREOCCUPATION=1, BELIEF=0). `BRAIN_MIND_PREDICT_CONSUME=0`,
`_LIKELY_NEXT=0`, `_OFFERS=0` (:1198-1204; code defaults False,
`mind/src/mind/predict.py:554-556`). The music offer ("music_start >= 0.7 ->
music_pick") is off.

**Evidence.** They run: results 68:542 "`mind.predict|b|7
mind.preoccupation|b|4`"; results 89 (`89-mind-quality-bar-baseline.md:7-12`):
preoccupation "returned a concern on **12 of 12** bundles". No voiced
reflective fire found in results.

### 1.4 Feel verdicts -> mood -> body

**Meant to do.** A `feel` verdict raises a mood episode
(`route_effects.py:477-487` -> `apply_emotion` -> `mood.raise_episode`); the
mood tints the voice prompt and the body's ambient pose.

**Path.** `state.mind.mood` is read (a) by the voice prompt's self block
(`brain/src/brain/context/self_block.py:18-19`) -- affects replies to Ryan,
not an action; (b) by `ConvergeState._mood_frame`
(`brain/src/brain/body/server.py:237-299`), whose only caller is the
connect-time converge (`server.py:192`). **No periodic mood push exists**
(grep `build_mood` / `_mood_frame`: no other caller). The body's
`MoodVoice` (`body/src/body/motion/voices.py:458`) therefore gets a mood
only when the socket reconnects. `route.feel_effect`'s dv/da are computed
and deliberately ignored (`route_effects.py:28-33,466-474`).
**Reaches actuator: partial (connect-time only).**

**Evidence.** Results 14:3863 "`feel` 3" in an hour; results 43 B.4 (cited in
`server.py:239-247`): before the fix "the converge push has never carried a
mood frame". No results line shows a mid-session mood change moving the body.

### 1.5 Soma (interoception beats)

**Meant to do.** Five vitals (sight, room-sense, mind, memory, disk) with
hysteresis; a fault is "felt once" as a beat (`mind/src/mind/soma.py:1-30`).

**Path/gate.** "`soma_enabled` ... gates **admission only**, default False"
(`soma.py:22-24,409`). `MindLoop.tick_soma` calls `soma_engine.tick` with no
`admit_beats` (`loop.py:310-314`), so beats are never admitted. Output only
feeds the self block. **Ends without action.** Evidence: none found.

### 1.6 Rituals (morning greeting, welcome back)

**Meant to do.** "fires deterministically ahead of the cadence gate"
(`mind/src/mind/rituals.py:1-10`); the spool has a `ritual` row that pushes at
once (`residents.py:653-654`, `deliver.py:74`).

**Path.** `rituals.claim` (`rituals.py:521`) has **no caller** in brain/src
(only `context/views.py` imports the module, read-only). The one place that
sets the ritual flag hard-codes it: `"is_ritual": False` (`loop.py:555`).
No producer for `trigger="ritual"`. **Ends without action (unbuilt wiring).**
Evidence: none found (results 14:3866 "the one thing in the spool is D.9's
emptied `mind.proposal.ritual` row").

### 1.7 Intentions and route intents ("when X, do Y"; "remind me")

**Meant to do.** The robot's own conditional intentions
(`mind/src/mind/intentions.py:1-20`) and what someone said they would do
(route intents, `mind/src/mind/route.py:651-735`); a bind adds
`BIND_BONUS` 12 pressure (`route.py:65-66`).

**Path.** `mind.intent` extraction runs (`residents.py:381-486`,
`route_engine.add_intent` at `:457`). But `match_intent` / `fire_intent` /
`record_bind` have **no caller** anywhere (grep), and `context_for` never
sets `bind` (`route_effects.py:232-250`), so `Bid.bind` is always False.
`intentions.py` has only nightly mint/sweep/reconcile; the brief's INTENTION
and GOAL sections are `_absent`. **Ends without action.**
Evidence: results 104 cites 23 `intent_call` rows (extraction), results 89
says Tier B over-extracts (9 of 28 false). No bind ever.

### 1.8 Face-following gaze and body-follow (reflex motion)

**Meant to do.** Perception's gaze stage writes contract-4.10 frames; the
brain's relay pushes them to `/robot`; the body's `GazeConsumer` /
`AttentionVoice` tracks the face and body-follow pans the head
(`deploy/brain.env.example:80-105`, `body/src/body/motion/voices.py:1219`).

**Path.** `perception` gaze stage -> `$XDG_RUNTIME_DIR/hexapod/gaze.json` ->
`brain/src/brain/body/gaze_relay.py` (16 Hz) -> hub `broadcast_robot` ->
`body/motion/consumer.py:209-214`. **Reaches the actuator: yes.**

**Gates.** Writer `PERCEPTION_GAZE_PATH` ships commented out
(`deploy/perception.env.example:107`); relay `BRAIN_GAZE_RELAY` default on
(`brain.env.example:100-105`). `LOOK_AT_PERSONS = False`
(`brain/src/brain/body/look.py:108`) is a different thing: the LLM's
`[LOOK:person]` tag, off "by your word" (RYAN-DECISIONS item 16).

**Evidence.** Results 111 (`111-phase-5-carried-items.md:335`):
"`gaze_relay {... pushed 22,576, delivered 22,576, dropped 0}`" and
"`body_follow {bound true, hold_s 5.0, fires 1628}`". **Live and firing.**

### 1.9 Rest / sleep (drowsiness on a clock)

**Meant to do.** Wakefulness decays with time; the robot gets drowsy and
takes a sleeping pose; a person or its name wakes it
(`brain/src/brain/body/rest_watch.py:1-40`).

**Path.** `RestWatcher` ticks every 20 s, writes `state.rest`, and sends
`rest` frames when depth moves (`rest_watch.py:13-34`); started at
`app.py:2343`. Body `RestingVoice` / doze nod. **Reaches actuator: yes.**
Gate `BRAIN_GATE_REST` default shadow (`turn/gates.py:357,397`;
`brain.env.example:484` `=shadow`); RYAN-DECISIONS item 13 says it is
enforcing live since task 111. Rest also damps the inner voice (1.1, W_RESTING).

**Evidence.** Results 111:520 "98 live `resting` rows since 2026-09-18";
results 115 via RYAN-DECISIONS:280-285 "the doze 'nod' ... a head-up catch
every 20.3 s".

### 1.10 Body-local idle behaviour (Pi)

- `GlanceDriver` idle glances/explore: `IDLE_REFRESH_ENABLED = False`
  (`body/src/body/motion/idle.py:130`), constructed `GlanceDriver(None)`
  with no attention source (`body/src/body/shell/app.py:728`). **Off.**
- `MotionReactionVoice` (watch in-frame motion): "default-OFF"
  (`voices.py:1371-1395`, gated on `MOTION_REACT_ENABLED`).
- Breathing, speech wobble, startle impulses: continuous animation, not
  decisions.

### 1.11 SEV (scene events) and gist

Perception describes clips of motion (5,463 describes/day, results 106:492)
and writes `sev_event` rows. "IT NEVER ACTS. ... it never wakes the agent or
moves a value" (`perception/src/perception/sev.py:2308-2309`). The brief's
SCENE/HAPPENING sections that would carry it to the appraiser are `_absent`.
**The richest signal about the room reaches no decision.**

### 1.12 Sounds, gestures, emotion frames

`sfx.py` (ack chirp, waiting, tool chirp: all tied to a turn,
`brain/src/brain/body/sfx.py:1-25`); `gesture.py` (double tap -> mute, a
person's touch); `emotion.py` (`[EMOTION:]` tags in a reply). All reactive to
a run; they act autonomously only when the run itself is a presence or IV
delivery.

### 1.13 Scheduler / nightly

`jobs.yaml` holds `boundary_0400` and `prefix_rewarm` only (internal). Nightly
(becoming, episodic, people, curiosity integrators) writes memory; no job
submits a speaking turn. Briefing fetch/summary writes files; nothing speaks
the briefing (`mind/src/mind/briefing.py` has no brain importer).

---

## 2. Summary table

| mechanism | intended action | reaches an actuator? | gated by | ever observed |
|---|---|---|---|---|
| Inner voice (appraise->act->propose->deliver) | speak unprompted, with emotion/look tags | yes (complete in code) | BRAIN_MIND_LOOP (on); presence via room_now; brief-key dedupe; appraiser prompt "rare" act; dampers (quiet 23-08 = 22, told-silent 26, rest up to 22, conversing 20, recency 40); deep-night veto; 25 s/120 s lull; 45 s moment TTL | bench 2026-09-07 (results 14 D.9.8); live: 0 acts in measured hours (results 14, 18); 1 `iv_proposal_deliver` of 70 non-voice runs since 09-19 (results 106) |
| Presence wakes | greet an arrival / a lingering stranger | yes | BRAIN_MIND_PRESENCE_WAKES, code default OFF, not in env example; perception tick + camera; 120 s staleness | yes: 73 spoken wakes through 2026-09-25 (results 35:1751); none recorded after |
| Loom / reverie / preoccupation / predict | thoughts that become things to say | partial: only via inner-voice `act`; predict's sections absent | on (replay, belief off; predict consume/offers off) | run (results 68, 89); never voiced on record |
| Feel -> mood | visible mood in pose/voice | partial: mood frame only on socket connect | none | feel verdicts yes; mid-session body change none |
| Soma beats | say "I can't see" etc. once | no: admit_beats never passed | soma_enabled default False | none |
| Rituals | morning greeting, welcome back | no: claim() has no caller, is_ritual hard-coded False | n/a (unwired) | none |
| Intentions / intent binds | act on "when X" / reminders | no: match/fire/bind no caller | BRAIN_MIND_INTENT on (extraction only) | extraction rows only |
| Gaze relay + body-follow | look at and follow faces | yes | PERCEPTION_GAZE_PATH (commented in example; armed live) | yes: 22,576 frames, 1,628 body-follow fires (results 111) |
| Rest / sleep | get drowsy, sleep pose, wake on arrival | yes | BRAIN_GATE_REST (shadow in example; enforce live per item 13) | yes: 98 resting rows (results 111) |
| Body idle glances / motion reaction | glance around, watch motion | would (body-local) | IDLE_REFRESH_ENABLED False; MOTION_REACT off | none |
| SEV / gist | notice events | no: "never acts"; brief SCENE/HAPPENING absent | PERCEPTION_SEV=1 | describes 5,463/day, zero decisions |
| proactive / ritual triggers | scheduled/proactive speech | no producer | n/a | none |

---

## 3. Diagnosis, ranked

1. **The only deliberative path is starved at its input.** 14 of 27 brief
   sections are hard-wired empty (`brief.py:444-472`), including everything
   perception now produces (SCENE, HAPPENING, OBJECTS, PERSON-STATE,
   DIRECTED-AT-ME). A static brief is deduped (`loop.py:445`) so the model is
   rarely asked: 119 appraisals in a day (results 106:494), 1 in a multi-hour
   window (results 68:542). When asked, the appraiser has little to be salient
   about and its prompt says act is rare; measured verdicts: hold 16, note 7,
   feel 3, act 0 (results 14:3863).
2. **The route's dampers make a bare act nearly impossible outside a narrow
   window.** ACT_BID 16 vs threshold 14 leaves 2 points of headroom; quiet
   hours (22) cover 23:00-08:00, told-silent (26) lingers ~20+ min, rest
   depth adds up to 22, and escalation from `note` needs 14 of accumulated
   pressure (max observed 9.205, results 14:3864).
3. **Presence absence stops the loop entirely.** Overnight 1,322 of 1,322
   ticks were `absent` (results 18:2605); `room_now` older than 360 s,
   `camera_ok` false, or a count of 0 all read absent (`residents.py:121-148`).
4. **Half the designed autonomy is unwired.** Rituals (no `claim` caller,
   `is_ritual` False), soma beats (never admitted), intent binds (no
   match/fire caller), predict offers/consume (off), proactive/ritual triggers
   (no producer), body idle glances (off), mood only on reconnect, SEV "never
   acts". None of these can produce an action as the tree stands.
5. **The one proven autonomous speaker is off in code and absent from the
   deploy example.** Presence wakes work (73 spoken greetings) but only while
   `BRAIN_MIND_PRESENCE_WAKES=1` is in the live env; a default deploy has
   none.
6. **Operational state since 2026-09-25.** Mic muted 09-25 18:19Z to 09-28,
   Pi without an app from 09-28 04:52Z, phantom-tap mute 09-28 12:20Z, dev
   stood down 09-28 19:5xZ (RYAN-DECISIONS header, items 6, 18, 21). Nothing
   autonomous is on record after 2026-09-25T17:20Z, but the repo cannot say
   whether that is absence of behaviour or absence of measurement.
