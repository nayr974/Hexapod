# Autonomy: what RRRobot built, what Hexapod has, and why Hexapod does not act

Ryan, 2026-09-30, in the cloud session:
- "One of the goals for this project was complex emergent behaviour, but to date
  the robot has not taken any autonomous actions. What systems are built that
  should drive autonomous behavior?"
- Then: "compare the findings to the architecture described in the RRRobot
  project and document the differences."

**Sources.**
- **RRRobot** at `3d074cd` (2026-09-07), the same commit `docs/rules/` was
  extracted from. Its design documents were read beside its code:
  `docs/personality-architecture.md`, `AGENTS.md`, `brain/ARCHITECTURE.md`,
  `workspace-engines/scripts/*`, `brain/reachyd/*`, `service/app/presence.py`
  and `robot/src/rrrobot/*`.
- **Hexapod** at `594ee40`: `brain/`, `mind/`, `perception/`, `body/`,
  `REWRITE-PLAN.md`, `docs/rules/` and `docs/results/`.

Two read-only research passes produced the detailed maps
(`bench/128/cloud/rrrobot_autonomy.md`, `bench/128/cloud/hexapod_autonomy.md`).
Every claim this document leans on was re-read in the code by the author.
**RRRobot's live knob file (`vision_knobs.json`) is not in its repo**, so
"live" for RRRobot means what `AGENTS.md` (checked against the machine on
2026-07-15) or the architecture document says. Nothing here was measured on a
box.

## 1. The answer in one page

**The robot has acted without a turn, but only reflexively:**
- 73 spoken arrival greetings (results 35:1751);
- face-following gaze, "pushed 22,576" (results 111:335);
- falling asleep and waking, "98 live `resting` rows" (results 111:520).

**It has almost never decided to do something.** The deliberate path, the
inner voice, delivered once in live service (results 106:911).

The reason is not one bug. Hexapod ported RRRobot's **gate** faithfully and
not the **engines that feed it**:
- **The pressure formula is RRRobot's, constant for constant.** Both have
  `ACT_BID=16`, `ESCALATE_PRESSURE=14`, `W_QUIET=22`, `W_TOLD_SILENT=26`,
  `W_RESTING=22` and `W_RECENCY=40` (`mind/route.py:62-88` against RRRobot
  `inner_voice_route.py:32-98`). That formula makes an act hard on purpose.
- **In RRRobot most unprompted speech was meant to enter through other
  doors:**
  - the **proactive tick** every 5 minutes (08:00 to 22:00), which RRRobot's
    own docstring calls "the ACTUATION engine";
  - **rituals**, claimed by that tick;
  - **Pursuit**, a silent worker with one share line a day;
  - **intentions and binds**, scanned by the S1 daemon;
  - the **wordless bid**.
- **Hexapod built none of those doors,** or built them without a caller. What
  it kept is the one door designed to open rarely.
- **The door it kept is also starved.** RRRobot's appraiser saw the **camera
  frame** on every tick, and ticked every 5 s. Hexapod's appraiser gets no
  image, ticks every 10 s, and 14 of its 27 brief sections are wired to
  `_absent` (`brain/mind_loop/brief.py:444-472`). A brief that has not changed
  skips the model call, so the gate is rarely even asked.

## 2. The two architectures side by side

### RRRobot: one spine, many doors, one mouth

`docs/personality-architecture.md:69`: "One spine carries all behavior:
**perception → Unconscious Thoughts (S1) → Compulsions (the gate) → Inner Voice
(S2) → speech/action**."

| layer | RRRobot | Hexapod |
|---|---|---|
| Body reflexes | Pi, 47 Hz motion voices: breathing, face-tracking gaze, an **idle room scan after 30 s** with no face, DoA turn, motion interest, emotion bumps, rest slump | Pi, the `body` package. Gaze relay and body-follow are live; idle glances are off (`IDLE_REFRESH_ENABLED = False`, `body` `idle.py:130`); motion reaction is off by default |
| Perception | The Mac presence loop; presence wakes are the only perception events that wake the mind | gx10-1 perception (faces, SEV describes, gist, objects, room). Presence wakes are wired but **off in code** (`BRAIN_MIND_PRESENCE_WAKES`, `mind_loop/loop.py:140`), absent from `deploy/brain.env.example`, and on in the live env per results 35 |
| System 1 (the appraiser) | A launchd daemon, **every 5 s** while someone is present. Brief plus the **camera frame** (the Glance and Watcher), one thought, hold, feel, note or act | A scheduler job, **every 10 s** (`TICK_S = 10`). The brief has 14 of 27 sections empty, and **no image** |
| The gate | `P = dial·(1+g_affect)·max(0, bid+pressure−dampers) ≥ θ` | the same formula and constants |
| System 2 (the proposer) | A read-only Inner Voice resident (Claude CLI, Sonnet); at most one `PROPOSE:`, plus self-effects | Ported: propose, then deliver (`mind_loop/deliver.py`) |
| The mouth | FAST, the only process that speaks; `SAY:` or `STAY_SILENT` | The run engine and gateway; the body speaks any reply on the session |
| Proactive cadence | `proactive-tick` `*/5 8-22`, the needs pick the lane: connection goes to the IV, growth and stimulation go to Pursuit | **None.** A `proactive` priority exists (`turn/states.py:78`) and nothing submits it |
| Pursuit | A third resident, "hands and no mouth": research, goals, solo music, one share line a day | **None** |
| Rituals | Learned social beats, claimed by the proactive tick | Modelled (`mind/rituals.py`, and a nightly faculty) with **no claim caller**; `is_ritual` is hard-coded False (`mind_loop/loop.py:555`) |
| Intentions and binds | The S1 daemon scans intentions due and binds with what Ryan said earlier | Extraction on; `match_intent`, `fire_intent` and `record_bind` have **no caller** |
| Wordless bid | A turn, an antenna perk and a chirp, with no words | **None** (no `bid` frame in brain or body) |
| Soma beats | Felt vital transitions in the brief | Transition machine ported; beats never admitted (`admit_beats` default False and never passed, `mind/soma.py:409`) |
| Mood to body | Tags in FAST's speech; ambient `MoodVoice` built but **off** (`REACHYD_MOODPUSH=0`) | Tags in replies; the mood frame is sent only on socket connect |
| Nightly and weekly | digest, opinions, things, becoming, correspond, rhythm-fold, reflect, eras | 18 faculties registered, including becoming, reflect, eras, loom, reverie, replay and rituals. **No `correspond`, `things`, `taste-verdicts` or `activity-novelty`** |

### How the design expected emergence, and where Hexapod breaks the loop

RRRobot's own terms, from `docs/personality-architecture.md` §1 and the
README:
- "emergent, not scripted";
- "Pressure, not rules. Cadence emerges";
- "Affect is a gain, never a command";
- "grounded in real signal";
- a fast loop in seconds and a slow loop nightly, where "the conversation
  forgets, the character remembers".

The loop only turns if both halves move:

1. **The fast loop needs material.** In RRRobot, perception, the camera glance,
   needs, goals, curiosities, intentions and rituals all write lines into the
   brief. Hexapod's brief omits SCENE, HAPPENING, OBJECTS, PERSON-STATE,
   DIRECTED-AT-ME, OPPORTUNITY, INTENTION, GOAL, PREDICTION and RHYTHM, even
   though perception now produces most of that. So the appraiser rarely sees
   anything new, and at `act 0` it does not fire (results 14:3863, 18:2605).
2. **The slow loop needs lived material.** Becoming turns the day's voiced
   moments into tomorrow's goals, curiosities and intentions. Hexapod runs the
   nightly faculties, but almost nothing autonomous is lived during the day,
   and its **arming outputs** (intentions, rituals) have no daytime caller to
   fire them. The loop closes on paper and not in the house.

## 3. The differences, ranked by how much they explain

| # | difference | effect | evidence |
|---|---|---|---|
| 1 | **No proactive tick** (RRRobot's "ACTUATION engine", about every 15 minutes when present, capped at 40 a day) | The main designed source of starting a conversation is absent. Rituals, which it claims, cannot fire either | RRRobot `workspace-engines/scripts/proactive-tick.py:1-15`, `jobs.yaml:72-76`; fully specified in `docs/rules/mind-faculties.md:53, 231, 649`; not dropped by `REWRITE-PLAN.md` §6.4, and never built |
| 2 | **The brief is half empty and has no camera frame** | The appraiser is asked rarely (the brief-key dedupe) and has little to react to | `brief.py:444-472` (14 `_absent`; its own comment says eleven); no image in `mind_loop`; RRRobot `inner_voice.py:3817-3825` (the Glance) |
| 3 | **Unwired arming outputs**: intentions, binds, rituals, soma beats, predict offers | The nightly loop plans things that no daytime code fires | `mind_loop/loop.py:555`; no callers of `match_intent`, `fire_intent`, `record_bind` or `rituals.claim`; `soma.py:409` |
| 4 | **No Pursuit and no wordless bid** | There is no action without speech: no silent doing, no contact without words. RRRobot's lower-cost behaviours are missing | RRRobot `iv_proposal.py:49-53`, `engine.py:1236-1267`, `audio_coordinator.py:1189-1213`; nothing equivalent here |
| 5 | **The same strict gate** | The gate is RRRobot's by design (act = 16 against θ = 14; quiet hours −22, rest −22). It was never RRRobot's volume knob, so porting it alone gives a quiet robot | `mind/route.py:62-88` |
| 6 | **Presence wakes off in code and missing from the env example** | The one autonomous speaker that works needs a live env line to exist | `mind_loop/loop.py:140, 183`; `deploy/brain.env.example` |
| 7 | **Body idle behaviour off** (idle scan, motion reaction; mood push off in both) | The body looks inert between turns | `body` `idle.py:130`; RRRobot `AGENTS.md:157-158` |
| 8 | **The robot has barely been able to act since 2026-09-25** (muted, no app, phantom mute, stand-down) | No recent observation is possible either way | RYAN-DECISIONS items 6, 18, 21; the handoff's 2026-09-28 19:52Z stand-down |

## 4. What is the same, deliberately

- The pressure formula, its constants, its hard gates (deep night, a live call)
  and the "affect is a gain" structure.
- Read-only deliberation: the proposer cannot speak, and delivery is a separate
  step with a lull (25 s, or 120 s for reflective proposals).
- Rest as a continuous depth with a name gate.
- The reflective faculties on refractories, and nightly Becoming, weekly
  Reflect and Eras.
- The firewall between speculation and belief: reflective sources are tagged,
  and only voiced realisations write back.

## 5. What this does not establish

- **Whether RRRobot, running, produced the volume the design intends.** Its
  runtime record is not in this repository. Its `AGENTS.md` and the
  architecture document assert that the lanes were live, and the code shows
  callers. That is evidence the lanes were wired, not a count of what they did.
- **Which of Hexapod's live knobs are set today.** No live env file was read;
  the knob states above come from code defaults, `deploy/` files, and the
  results files quoted.

The follow-up is a parallel architecture design for Hexapod's brain that states
what each system is FOR (`docs/architecture/`, next), so that "ported" and
"doing its job" can be told apart.


## 6. Re-read against the architecture of record, 2026-10-14 (Ryan: "this guiding vision is missing in the Hexapod project")

Ryan, 2026-10-14: "Review the architecture we were intended to port and compare it to
what we've built ... We've changed a number of things for the better, but I
feel like this guiding vision is missing in the Hexapod project in comparison."
Source re-read in full: `C:\Repos\RRRobot\docs\personality-architecture.md`
(323 lines, read-only). Hexapod read at origin/main the same hour: `mind/`,
`brain/mind_loop/`, `brain/social/`, `brain/context/`, `brain/console/`,
`REWRITE-PLAN.md` 6.4, `docs/architecture/social-autonomy-design.md` 2 and 3.7,
`docs/architecture/social-autonomy-plan.md` F to H, `docs/rules/mind-*.md`.
Live knob states are from the code's tables and the handoff, not a box read.

### 6.1 The finding in one paragraph

RRRobot has one document that says, in present tense, what every system of the
mind is FOR and how they combine, with a maintenance contract ("the architecture
of record; update it with every architectural change; mark anything not running
BUILT-OFF or DEAD"). Hexapod has no such document. It has a port specification
(`REWRITE-PLAN.md` 6.4: keep, re-derive, drop), three rules extractions (689
rules with sources), a design for the SOCIAL layer (`social-autonomy-design.md`,
requirements 1 to 7 and layers L0 to L6), a build plan for it, and this
comparison, whose own last line promised "a parallel architecture design for
Hexapod's brain that states what each system is FOR" and delivered the social
half. Everything else about the mind lives in docstrings, results files and the
handoff. So a brief is a defect or a measurement, never "the system this serves";
a faculty can be retired as a side effect without anyone noticing what was lost
(the inner voice, 2026-10-12 to 10-14); and a reader cannot tell "ported" from
"doing its job" without reading code. That is the gap Ryan feels, and it is a
document and a convention before it is any one missing engine.

### 6.2 The seven commitments (RRRobot section 1), one by one

| commitment | Hexapod | verdict |
|---|---|---|
| Grounded in real signal | reflective sources tagged; writeback only on a VOICED realisation; provenance on curiosity answers; the store is append-only ledgers with declared row keys | **kept, and stronger** (the row-key declarations and the receipts are a discipline RRRobot did not have) |
| Pressure, not rules | the pressure formula kept constant for constant (`mind/gate.py`), but the CADENCE now comes from the person's bids and the scene's openings, with rungs and a per-person refractory, one draw per episode (design 3.4 to 3.6) | **changed for the better**: the robot acts when there is an opening, not when a timer or a threshold says so |
| Affect is a gain, never a command | `drive_net = max(0, bid + pressure - dampers)`, gain applied after, clamped at night; `pressure` is passed as a literal 0.0 at the one production call (139.1) so D1's pressure mechanism reaches no decision | **kept exactly; one term inert** |
| One mouth, by construction | one `submit()`, one speaker; read-only enforced at the registry today and at execution from 177 (decision 70); the inner voice and pursuit sessions do not exist to be excluded | **kept** |
| Precision over recall in perception | deterministic room model, tri-state presence, `in_view` by detection age, the gist off the hot path; SEV describe on motion | **kept** |
| Gradients, not gates | rest as a depth; dampers continuous; sleep is now a HARD door by Ryan's rule (67, 69) and openness has five states | **kept, with one deliberate hard gate added on his word** |
| Knobs are rollout, not configuration | allowlist knobs, each with a way back; two knob polarities in one env file (the denylist family) | **kept; the old denylist knobs are the debt** |

### 6.3 The stack, section by section

| RRRobot section | what it is | Hexapod today | status |
|---|---|---|---|
| 2.1 room model | faces, identity banks, pose, objects, depth, `ROOM.md` | perception: faces and anonymous banks, objects with persistent keys, room row, gaze; no pose model, no depth | **live**; pose and depth not carried |
| 2.2 SEV | motion-triggered VLM descriptions, novelty dedupe | SEV ported (`sev.py`), the gist once a minute | **live** |
| 2.3 engagement valve | `deep_focus / available / receptive`, held impulses | the scene's openings (attentive episode, ambient gate), openness (five states), the held queue in D1 | **live, under new names** |
| 2.4 rhythm and prediction | expected-but-not; surprise only | both ported as faculties; rhythm comparator ticks; predict's surprise reaches no consumer | **ported, consumer missing** |
| 2.5 ambient audio | CLAP listener, seam unwired even there | not carried | **not built** (RRRobot's own status was "unwired") |
| 3.1 Unconscious Thoughts | the 5 s appraiser with the Glance and the Watcher | the 10 s appraiser, no frame, 14 of 27 brief sections absent; SUPERSEDED by the moment gate on the robot since 2026-10-12 | **retired** |
| 3.2 Compulsions | the pressure gate | the same arithmetic in `mind/gate.py`, called by the moment gate | **live** |
| 3.3 the Inner Voice (S2) | the read-only deliberator: reasoning on its own session, self-effects (goal, note, reflect, remember), at most one proposal | ported as propose/deliver with `apply_self_effects`; left with no arming hand by the switch; the design's not-carried table had already deferred "the IV self-effects" to "L4 job 1 gains a self-effect channel in Phase E", and Phase E built L4 words only | **retired as a side effect; RYAN-DECISIONS 71 reframed on his word** |
| 3.3 persist-inversion | FAST persists spoken text only | `speech_outcome` on every turn; the console renders from the live stream | **kept** |
| 3.4 the hands | one registry, families per process; HA, Roon, briefing, search, remember, camera, rest, mute | one registry with `read_only` flags; memory, camera, deep_think, enrolment, briefing (live today), HA and Roon STATUS readers; no web search tool, no Roon play transport (`NOT_BUILT`) | **half**: the robot can remember, look and read the news; it cannot search, play music or run a home |
| 4.1 mood, 4.2 needs, 4.5 soma and rest | | mood, drives, soma (beats not admitted), rest depth and name gate; mood pushed to the body on change (A3) | **live**; soma beats off |
| 4.3 tastes, 4.4 opinions | the robot's own likes; concept-tastes nightly | taste store ported; verdicts, concept tastes and `taste_gain` not carried; opinions nightly | **partly**; no daytime consumer |
| 5.1 goals | a few self-set goals with concrete revisit cues; a project closes only on an artefact | **no engine**: `becoming.py` names `goals` as having "no engine in this slice" and reads an empty corpus | **not built** |
| 5.2 curiosity | three-tier intake with provenance | ported; `candidates.py` feeds the gate; curiosity's value is 0 to 1 against a floor of 3.0 so it can never clear rung 2 (139.1) | **live, cannot act** |
| 5.3 intentions | perceivable trigger, doable action, scanner-fired | extraction on; `match_intent`, `fire_intent`, `record_bind` have no caller; intentions write agenda items instead | **ported, fires nothing** |
| 5.4 rituals | learned social beats, claim/honor | modelled; an agenda writer; no claim caller | **ported, fires nothing** |
| 6.1 proactive cadence | the 5-minute tick, needs pick the lane | replaced by openings, by design (section 2 of the social design) | **replaced, deliberately** |
| 6.2 pursuit | hands, no mouth: research, goal steps, an artefact shelf, solo music, one share line a day | **nothing**: Phase F ("own activities": watching, reading as silent research, dozing, music) is designed and unbuilt; `mind/activities.py` does not exist; no web search tool | **not built** |
| 6.3 solo music | hard-bounded Roon play | Roon play transport `NOT_BUILT` | **not built** |
| 7.1 three context tiers | Room (live), Self (live), identity files | `Now` -> `Room model (live)` -> `Self (live)` in `context/assembly.py`; `bootstrap.py` for the identity files (the persona files were placeholders at results 18; whether Ryan's are in is a read owed) | **kept** |
| 7.2 recall | two tiers, warm cache between turns | `context/recall.py`, `warm_loop.py` | **kept** |
| 7.3 Becoming | one comprehension, fourteen integrations | the faculty pool, sized deadlines, gaps and retries; 18 faculties | **kept, and more robust** |
| 7.4 idle cognition | loom, reverie, replay, preoccupation, beliefs | all five ported as armed jobs; loom, reverie, preoccupation ON, replay and belief OFF by the code table; their only daytime consumer is the agenda, collected only behind the speech knob | **live, half consumed** |
| 7.5 autobiography and soul | episodic, eras, people; SOUL self-authored under a floor | episodic, eras, reflect, people ported; the weekly soul rewrite under a byte-guarded floor: not located in this read | **mostly; the soul floor a read owed** |
| 8 firewalls | eight one-way valves | reflective tags, voiced-only writeback, read-only mechanical, provenance quarantine; the echo cut and the private-session recall exclusion not verified here | **kept where the system exists** |
| 10 console | an observatory organised World -> Perceive -> Feel -> Think -> Act -> Remember; every faculty gets a view | `console/domain_views.py` and `mind_views.py` with per-faculty cards; the six-domain map as the navigation: not verified | **partly** |
| 12 conventions | a faculty must feed the stack, route state, ground, prefer gradients, consolidate nightly, ship a knob, get a console view, document itself HERE | CLAUDE.md is a far stronger ENGINEERING discipline (receipts, row keys, writer-built fixtures, the privacy rules); nothing requires a change to name the system of the mind it serves or to update an architecture document | **the gap, in process terms** |

### 6.4 What Hexapod did better, so it is not lost in the comparison

- Openings and rungs instead of a timer: the robot acts at a moment the person
  made, and a wordless rung costs less than words.
- One decider, one copy of the gate arithmetic, a probability head for the
  closed questions (3.11), per-person receptivity (G1).
- Sleep as a rule (67, 69) and openness as a visible state the body renders.
- The store: declared row keys, append-only ledgers, counts never text, a
  nightly pool that records gaps and retries; receipts before any publish.
- Perception's identity rungs and the demotion legibility (168, 174).

### 6.5 What is missing against the vision, ranked

1. **The document and the convention.** `docs/architecture/personality.md`:
   Hexapod's architecture of record in RRRobot's terms (present tense, what each
   system is FOR, how they combine, the four traces), every system marked LIVE,
   BUILT-OFF or NOT BUILT, with the maintenance contract; and a CLAUDE.md rule
   that every brief names the section it serves and a landing updates the
   document in the same push. Without this the next retirement-by-side-effect is
   certain.
2. **The inner life** (RYAN-DECISIONS 71, reframed on his word): a between-turns
   faculty whose outputs are writes (mood, moments, memories, curiosities, agenda
   items) and never speech; the self-effects channel the design deferred to
   Phase E and never built.
3. **Hands when alone**: Phase F's own activities, a web search tool, the Roon
   play transport; the robot has no silent doing, so stimulation is never
   discharged by anything but talk.
4. **Goals**: no engine at all; becoming reads an empty corpus for them, and
   growth as a need has nothing to point at.
5. **The firing side of wanting**: intentions and rituals plan and never fire;
   predict's surprise and rhythm's deviation reach no consumer.
6. **The appraiser's eyes**: the Glance (a frame on every appraisal, habituation
   through the Watcher) was named a loss in the design and deferred to F2.

### 6.6 What this re-read did not do

No box was read; knob states are the code's tables. The soul floor, the echo
cut, the private-session recall exclusion and the console's six-domain map were
not located in this hour and are marked as reads owed rather than absent.
