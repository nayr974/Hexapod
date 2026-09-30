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
