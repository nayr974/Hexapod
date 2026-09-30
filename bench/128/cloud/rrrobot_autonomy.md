# RRRobot (commit 3d074cd, 2026-09-07): how the robot was meant to act without a person's turn

Read-only research. Nothing was run, and no `.env`, secret or persona file was read for content
(`prompts/SOUL.md` and `USER.md` are only named here: `prompts/README.md` says they are snapshots of
the robot's self-authored soul, with a human-owned safety floor, and of the owner's operating
basics). All paths below are relative to `/home/user/rrrobot`.

**How to read "wired / live" below.** The repo has code and design docs. It does not have the live
knob file (`~/.local/share/reachyd/workspace/state/vision_knobs.json`), the launchd plists' env, or
any run logs. `AGENTS.md:134-156` warns: "**Code defaults LIE.** ... Always check the live file,
plists, and `.env`s — never trust a source default." For each mechanism, then, I give three things:
(a) whether a caller or scheduler entry exists in code (wired); (b) the code default of its knob;
(c) what the docs of record say about the live posture. For (c), `AGENTS.md` is "verified against
code and the live machine on 2026-07-15", and `docs/personality-architecture.md` is maintained so
that "unmarked systems are live" (`:5`).

---

## 0. The architecture of autonomy in one page

### Hosts and processes (`docs/personality-architecture.md` §11, `AGENTS.md` §2–3)

| Layer | Host / process | Role in autonomy |
|---|---|---|
| **Body (reflexes)** | Pi CM4, `robot/src/rrrobot` (the rrrobot app under Pollen's daemon) | This layer has no language model. It runs a 47 Hz vector-summed motion system (`motion/manager.py:1-26`) whose "voices" include breathing, face-tracking gaze, idle scan, DoA turn, motion-interest, emotion bumps, rest slump and speech wobble. It also runs touch detection. It renders brain frames (`assistant_delta` action tags, `rest`, `bid`, `mood`, `mute`). |
| **Perception** | Mac: `service/app/presence.py` (4 Hz hot loop), FRS, `engagement.py`; SEV detector (`workspace-engines/scripts/sev_detector.py`) | These processes turn pixels into files (`ROOM.md`, `room_now.json`, `person_events.jsonl`, `engagement.json`). **Presence wakes** (arrival / stranger dwell) come from here and are the only perception events that wake the mind directly (arch doc §2.1 "only face events wake the mind"). |
| **System 1: "Unconscious Thoughts" + "Compulsions"** | Mac launchd `local.reachy.inner-voice` → `workspace-engines/scripts/inner_voice.py` (the S1 daemon, 5 s tick per plist) + `inner_voice_route.py` (the pure gate) | This is the mind's metronome. Each tick it builds a brief, has a model appraise it (one thought plus hold/feel/note/act), and runs the deterministic pressure gate. Its outputs are a mood nudge, a filed note, or a wake to System 2. It also runs the idle reflective passes (Loom/Reverie/Replay/Preoccupation/Beliefs), the intention and opportunity scanners, curiosity bubbling, look-errands and idle delivery of pending proposals. |
| **System 2: the residents** | Mac `reachyd` (`brain/reachyd`), one FastAPI/asyncio process. Three warm model procs, each on its own session. | **FAST** (session `reachy`) is the one mouth; it answers voice/web and decides on wake turns (`SAY:` or `SAY: STAY_SILENT`). **Inner Voice / IV proposer** (session `reachy-iv`) is read-only; it deliberates and emits `PROPOSE:` plus self-effects. **Pursuit** (session `reachy-pursuit`) has hands and no mouth: it does silent background work. |
| **Scheduler** | Inside reachyd: APScheduler, `brain/reachyd/scheduler/jobs.yaml`, TZ America/Vancouver | It runs the cadence and nightly engines as subprocesses. These are `proactive-tick` */5 08–22, mood/soma/taste ticks, the nightly arc (digest → opinions → **becoming** 03:15 → correspond → session-reset 04:00 → rhythm-fold) and weekly `reflect` / `eras`. |
| **Inference host** | "cortex" GPU box, `cortex/` | It serves STT/TTS, turn-end detection (VAD/Smart-Turn, cortex DESIGN §5.4) and the Qwen LLM/VLM used by the appraiser and FAST. It has no autonomy of its own. |

### How the layers talk

- **Files as a bus.** Almost all cross-process state is JSON/JSONL under `workspace/state/`:
  `room_now.json`, `mood.json`, `inner_voice.json` (needs lane), `engagement.json`, `rest.json`
  (brain is the sole writer), `iv_proposals/` (proposal spool), `iv_self_effects/` (self-effect
  spool), `iv_held.json`, `curiosities.json`, `intentions.json`, `rituals.json`, `goals.json`,
  `moments.jsonl` and `lived.jsonl`. The live knob file `vision_knobs.json` is re-read per
  tick/turn (`AGENTS.md:130-133`).
- **One HTTP actuation seam: `POST /v1/wake`** (`brain/reachyd/app.py:584-619`, request model at
  `:39-51`). Every autonomous impulse enters the brain here with a `kind`. The kinds are
  `presence | inner_voice | proactive | ritual | iv_proposal | iv_proposal_deliver | pursuit`. Callers:
  `service/app/presence.py:1941` (presence), `workspace-engines/scripts/inner_voice.py:3424`
  (iv_proposal), `:1527` (iv_proposal_deliver), `:1859` (pursuit look-errand), and
  `proactive-tick.py:700/714` (iv_proposal or proactive/ritual, and pursuit), all through
  `reachy_common.reachyd_wake` (`reachy_common.py:328-376`).
- **One turn door: `TurnEngine.submit()`** (`brain/reachyd/turn/engine.py`). Each session is
  single-flight with priorities `voice/web 100 > inner_voice/iv_proposal/pursuit 40 > presence 30 >
  proactive/ritual 20 > iv_proposal_deliver 15` (`engine.py:51-56`; `ARCHITECTURE.md:276-281`).
  Real user turns preempt. Best-effort wakes get BUSY (202) instead of queueing (`ARCHITECTURE.md:278-281`).
- **Robot WebSocket `/robot`**: incremental `assistant_delta` text carrying inline action tags
  (`[EMOTION:x]`, `[LOOK:x]`, `[DANCE:x]`), exactly one terminal `run_state`
  (final/silent/aborted/error/bid), plus side-channel frames `mood`, `mute`, `rest`, `bid`,
  `tool_call` and `beeps` (`ARCHITECTURE.md:398-420`; robot handler `robot/src/rrrobot/brain_bridge.py:256-345`).
  Silence is structural: a declined wake is `run_state:"silent"` with zero deltas
  (`ARCHITECTURE.md:311-332`).
- **Model calls from engines** loop back through reachyd's `/v1/complete*` (`ARCHITECTURE.md:124-141`).

### The autonomy pipeline (the "spine")

`docs/personality-architecture.md:69`: "One spine carries all behavior: **perception → Unconscious
Thoughts (S1) → Compulsions (the gate) → Inner Voice (S2) → speech/action**. Every faculty in later
sections feeds *through* this stack."

```
perception files ─┐                    ┌─ needs/mood/taste (gain)      ┌─ goals/curiosity/intentions/rituals (wanting)
                  ▼                    ▼                               ▼
         inner_voice.py tick (5 s): brief → appraise (1 thought, suggest hold/feel/note/act, salience)
                  │                   → inner_voice_route.resolve(): P = act_dial·(1+g_affect)·max(0, bid+pressure−dampers) ≥ θ
         feel → mood.py emotion      note → inner_voice_notes.jsonl      act → POST /v1/wake kind=iv_proposal (session reachy-iv)
                                                                                     │
                                        IV proc (read-only): reasons → self-effects (GOAL/NOTE/REFLECT/REMEMBER → daemon applies)
                                                                     → ≤1 PROPOSE[shape]: → state/iv_proposals/ spool
                                                                                     │
                     delivered to FAST on the next voice/web turn, or by an idle `iv_proposal_deliver` wake
                                                                                     ▼
                              FAST: "SAY: <words + [EMOTION]/[LOOK]/[DANCE] tags>" or "SAY: STAY_SILENT"  (or a wordless `bid` frame)
                                                                                     ▼
                              robot: TTS + motion voices
Parallel lanes into the same door: presence wakes (FAST directly), proactive-tick (IV or pursuit), pursuit (silent),
nightly Becoming / weekly Reflect (state rewrites, no speech).
```

### Where emergence is supposed to come from (in the design's own terms)

`docs/personality-architecture.md` §1 (`:9-21`), README `:6-27`:
- "Reachy is a small desk robot whose personality is **emergent, not scripted**. There is no behavior
  tree that says 'greet Ryan in the morning' ... a set of interlocking systems each does one narrow,
  honest job ... and the character you experience is what happens when they run against real life
  for weeks."
- "**Pressure, not rules.** ... Urges accumulate, dampers push back, moods amplify, and speech
  happens when pressure crosses a threshold. Cadence *emerges*; nothing hard-codes 'at most N
  interjections per day.'" §3.2: "This is where the personality's *cadence* lives. Nothing
  schedules interjections; they precipitate."
- "**Affect is a gain, never a command.** ... it can never act on loneliness alone, because a gain
  times zero drive is zero." The code implements this structurally at `inner_voice_route.py:446-468, 518-532`.
- "**Grounded in real signal.** ... Systems that let the robot's own speculation feed back into its
  beliefs are treated as bugs" (the §8 firewalls: echo cut, persist-inversion, reflective vs lived
  sources, recognition-can't-learn, quarantine, attribution doctrine).
- "**One mouth, by construction**": deliberation and background work run in procs "mechanically
  incapable of producing audio" (the tool surface is asserted at spawn: `brain/reachyd/providers/ro_assert.py`).
- "**Behavior scales on gradients, not gates**". "**Knobs are rollout/rollback, not configuration.**"
- Two loops (README `:193-198`): "The **fast loop** ... runs in seconds: perception feeds the
  appraiser, the appraiser's urges accumulate pressure at the gate, felt state multiplies whatever
  survives, and a fired wake becomes a deliberated proposal, then speech or action. The **slow
  loop** ... runs nightly: everything the fast loop lived through becomes the material the
  character is rebuilt from. The wanting ledgers sit between the two." Trace §9 (`:274`): "the
  conversation forgets, the character remembers."
- The "brief" is "the central integration point of the whole architecture" (§3.1 `:75`). Each
  faculty contributes one line (NOW/OBJECTS/SCENE, WANTING, focus goal, open question,
  EXPECTED-BUT-NOT, INTENTION-DUE, RECALL, concept-tastes, ON MY MIND). The interactions happen
  in the appraiser reading them together, and in the gate multiplying drive by affect.
- Closing loops: an accomplishment discharges a need (§4.2, §6.2). A voiced realization folds back
  as a moment (writeback flywheel, `inner_voice.py:563-571`). Nightly Becoming turns lived moments
  into tastes/goals/curiosities/intentions, and these arm the next day's triggers (§7.3). Weekly
  `reflect` rewrites the self-portrait in SOUL.md (§7.5).

---

## 1. Mechanisms, one by one

### 1.1 System-1 appraiser ("Unconscious Thoughts")

- **Intent.** Arch §3.1: "A daemon ... ticks every ~5 seconds when someone is present. Each tick it
  assembles a **brief** ... sends it to a local model, and gets back exactly one *thought* plus a
  suggestion (`hold / feel / note / act`) and a salience. The thought stream is involuntary and
  mostly consequence-free." "It is the mind's metronome."
- **Implementation.** `workspace-engines/scripts/inner_voice.py:3457-4255` (`main()` `while True`).
  The order per tick is: liveness heartbeat (`:3508`); drain self-effects (`:3514`); idle-deliver a
  pending proposal (`:3519`); mine heard speech into an intent ledger (`:3524-3544`); rhythm
  comparator ≤1/min (`:3550-3556`); rest-transition moments (`:3561-3594`); curiosity decay and
  look-binding (`:3599-3612`); needs state (`:3630`); **idle reflective passes** (`:3633-3639`);
  presence gate (`:3646-3658`); held-impulse flush (`:3661`); build the brief with bind /
  opportunity / intention / directed-bid / SEV inputs (`:3686-3793`); skip if the brief is
  unchanged (`:3803-3806`); appraise (with the Glance, `_do_glance` `:3817-3825`) → `R.resolve`
  (`:3957`) → `execute()` (`:4147`).
- **The Glance / Watcher.** Each appraise carries the camera frame (`iv_glance`). With the Watcher
  (`iv_watcher`), successive glances run as one growing text episode, which gives semantic
  habituation. It emits `pull_intensity`, a standing want that feeds the gate
  (`inner_voice_route.py:78-98, 486-515`).
- **Gating.** Process start: `INNER_VOICE_ENABLED=1` or exit (`inner_voice.py:8-9, 3458-3460`).
  `INNER_VOICE_DRYRUN` logs instead of firing. Appraisal is **presence-gated**: `present_now()`
  requires a fresh `room_now.json` (≤360 s), `camera_ok`, and people or unknowns (`:115-134`).
  Tick interval: `IV_TICK_INTERVAL_S` (source default 10, plist 5: `AGENTS.md:78`). The Watcher
  scales the maintenance glance by rest depth (`:3801-3802`).
- **Wired/live.** Yes, as a launchd daemon (`AGENTS.md:78`). `iv_glance` and `iv_watcher` are code
  default False (`inner_voice.py:438, 507`) but live true per `AGENTS.md:137-139` and
  history 2026-07-11 ("the Watcher flipped LIVE").

### 1.2 Compulsions: the pressure gate (when an urge becomes action)

- **Intent.** Arch §3.2: `P = act_dial · (1 + g_affect) · max(0, bid + drive_pressure − dampers)`,
  "fire when P ≥ θ". The dampers are continuous (recency, quiet hours, told-to-hush, live
  conversation, rest depth). "There is **no act-count cap anywhere**."
- **Implementation.** `inner_voice_route.py:372-604` (`resolve`). Constants at `:32-98`: θ
  `ESCALATE_PRESSURE=14`, `ACT_BID=16`, `W_RECENCY=40` over `ACT_RECOVER_S=600`, `W_QUIET=22`,
  `W_TOLD_SILENT=26` (half-life 600 s), `W_CONVERSING=20` in a 10 s window, `W_RESTING=22`, gains
  `G_NEED=0.45`, `G_MOOD=0.50`, `G_TASTE=0.40`. Night clamps positive affect gain to 0
  (`:469-476`). Hard gates (`:345-370`) are `deep_night` (02–06, lifted only by a corroborated
  address), `live_call` and `private_moment`. The outcome tiers are act → `{"channel":"wake"}`,
  note, and feel → mood (`:615-628`).
- **Extras in the daemon.** Novelty and dup damping (`inner_voice.py:3883-3910`). The deep-focus
  hold queue: an act during the engagement valve's `deep_focus` is queued in `iv_held.json` and
  flushed when the window opens (`:4068-4092`, `_flush_held` `:2970`). A bind with Ryan's
  earlier-stated intent adds `BIND_BONUS=12` (`route.py:134`).
- **Knobs.** `pressure_mult_act` (0 = kill switch, `inner_voice.py:2904-2911`),
  `pressure_mult_need`, `pressure_mult_mood`, `quiet_start/end` (live 1/7 soft),
  `deep_night_start/end` (2/6 hard) (`AGENTS.md:139-142`, `:2891-2901`), `iv_conversing_damper`,
  `iv_addressed_recency_factor`, `reception_damper`.
- **Wired/live.** Yes; every tick calls it. A per-tick replay record goes to `state/gate_replay.jsonl` (`:3960`).
- Doc drift: the route module docstring still lists a "daily-cap" gate (`route.py:9`). The code and
  comments say it was removed (`:36-38`, `inner_voice.py:137-142`).

### 1.3 Inner Voice (System 2): read-only deliberation, then a proposal

- **Intent.** Arch §3.3: "When Compulsions fires — and for every autonomous lane (proactive,
  ritual) — the wake goes *here* first. It reasons freely, then emits structured output:
  **self-effect intents** ... and **at most one `PROPOSE:` line** ... Read-only is **mechanical**."
- **Implementation.** On an act, `execute()` builds an `[inner-voice] ...` observation specialised
  by carrier (bind / directed bid / curiosity / intention / generic) and a shape hint (ask /
  share-thought / play / comment). It POSTs `kind="iv_proposal"` to session `reachy-iv` off-thread
  (`inner_voice.py:3316-3451`). Brain side: `engine.py:1276-1279` routes to `_route_iv_proposal`
  (`:1484-1507`), which never emits speech. The response contract `IV_PROPOSER_FRAME` is injected
  by the engine (`brain/reachyd/turn/iv_proposal.py:113-127`). Parsing: `parse_iv_output`
  (`iv_proposal.py:146-182`). Self-effects go to `state/iv_self_effects/` and are applied by the
  S1 daemon: `GOAL <id> done` → `goals.py progress --done`, `NOTE` → `moments.py note`, and
  `REFLECT`/`REMEMBER` → journals (`inner_voice.py:1403-1467`). The proposal goes to
  `state/iv_proposals/` with a row TTL: moment 45 s, reflective 30 min, ritual 15 min
  (`iv_proposal.py:41-56`).
- **Gating.** `iv_proposer_mode` (default True; `inner_voice.py:491-496`). If it is off, the IV
  stays silent and there is no fallback to self-actuation (`:3324-3326`). The startup read-only
  assertion writes the knob to false and latches `iv_proposer_status.json` on failure
  (`AGENTS.md:226-230`; history: it was "silently fail-closed for 8 days" once).
- **Wired/live.** Yes. The IV is a claude CLI resident on sonnet-4-6 with an `mcp_ro` tool surface
  (`AGENTS.md:109`).

### 1.4 Delivery: FAST voices, acts on, or declines (including idle delivery)

- **Intent.** Arch §3.3: "A proposal is handed to FAST on its next turn with a small directive —
  act, speak, both, neither — and a pre-filter drops it if it has gone stale ... Persist-inversion
  kills speech confabulation structurally."
- **Implementation.** Delivery happens on a voice/web turn or on an idle `iv_proposal_deliver` wake
  (`engine.py:1184-1205`, `take_proposal_for_delivery`). Idle push: `_maybe_deliver_idle_proposal`
  (`inner_voice.py:1470-1536`). It needs 25 s without a turn for moment-row proposals, and 120 s
  without a turn and not deep_focus for reflective ones. Ritual beats go promptly. There is a 30 s
  cooldown, and a storm guard of one push per spool signature per 300 s. Per-shape directives
  (`iv_proposal.py:71-104`) say "**Default: act on it.**"; ritual beats "Default strongly to voicing
  it". FAST output uses the `SAY:` contract (robot prompt `workspace-engines/AGENTS.md:176-189`);
  `fail_open` applies for deliver turns (`engine.py:1525`). A reflective proposal survives
  `RESPOOL_MAX_DECLINES=2` silent declines (`iv_proposal.py:56`).
- **Wired/live.** Yes (the FAST resident is live on Cortex qwen3.6-27b, `AGENTS.md:108`).

### 1.5 Wordless bid (contact without content)

- **Intent.** A Connection-lane fire with "no assertable content" becomes a turn + antenna perk +
  chirp, with no speech (`inner_voice.py:4098-4106`; `iv_proposal.py:49-53`).
- **Implementation.** `_spool_bid` → spool (shape `bid`) → only on `iv_proposal_deliver` →
  `engine._deliver_bid` broadcasts `{"type":"bid","person":...}` and finalizes `RunState.BID`
  (`engine.py:1236-1267`). It refuses to spend if no robot is connected. Robot:
  `audio_coordinator.on_bid` → `queue_emotion("curious",0.4)` + `play_bid_chirp()` + a look at the
  person (`robot/src/rrrobot/audio_coordinator.py:1189-1213`; wired at `main.py:675-678`).
- **Gating.** Knob `bid_enabled` (code default False at `:4102`, live true per `AGENTS.md:151-153`).
- **Wired/live.** It is wired end to end in code. `AGENTS.md:291-295` (2026-07-16) says the robot
  half was "pending deploy" at that date. I cannot verify from the repo whether that deploy happened.

### 1.6 Presence wakes: greeting arrivals and approaching strangers

- **Intent.** Arch §2.1 "only face events wake the mind — a known person arriving, or an unknown
  person dwelling"; trace §9 "Someone walks in".
- **Implementation.** `service/app/presence.py:2073-2084` sends the arrival text
  "`[camera-presence] {name} just arrived...`" with guidance "Greet them by name briefly".
  `:1955-1970`: one dwell-based wake per anonymous person (`ANON_WAKE_DWELL_S=20`, `:221`),
  telling it to `[LOOK:<pid>]` and ask their name. `_fire_wake` (`:1877-1953`) also fires mood
  nudges and emotion episodes (arrival_warm → affectionate, unknown → surprised) and POSTs
  `/v1/wake kind="presence"`. The brain resets rest first so the body is awake before the greeting
  (`app.py:604-608`). The wake goes to the **FAST proc directly** (not through the IV;
  `dual_resident.py:24-27`, `engine.py:1525`).
- **Gating.** `PRESENCE_REGREET_AFTER=300 s` (`presence.py:101`); `PRESENCE_WAKE_DISABLED`
  (`:107`); an anon wake fires once per person, with the flag reset after >1 h absent
  (`:1956-1961`). Priority 30 means it never preempts a live user turn. FAST may decline with
  `SAY: STAY_SILENT` (robot prompt `AGENTS.md:154`).
- **Wired/live.** Yes. (`service/SERVICE_SPEC.md:187-235` and `service/PRESENCE.md:56-74` are stale
  and still describe OpenClaw `wake-agent.mjs` and per-track backoff. The code is reachyd `/v1/wake`
  with dwell-once.)

### 1.7 The proactive cadence, aimed by needs (speaking unprompted and starting conversations)

- **Intent.** Arch §6.1: "A scheduler job ticks every five minutes (daytime). It consults the
  elected need-lane ... a *connection* wake routes to the Inner Voice as proposal material;
  *growth* and *stimulation* route to **pursuit**. When alone, the cadence stretches on a
  need-scaled gradient."
- **Implementation.** `jobs.yaml:72-76` runs `proactive-tick.py` `*/5 8-22`. `proactive-tick.py:955-1171`:
  rituals first (`rituals.claim_due`, `:985`); then `decide()` (`:803-827`). Present gap is
  15 ± 4 min with a cap of 40/day. Absent gap is `_absent_gap` (`:765-800`): base 150 min × (1 −
  0.55·starve), floored at 60 min, × (1 + 0.35·fires today), with a cap of 10/day. Boredom shortens
  the gap (`BORED_GAP_FACTOR`, floor 5 min). Quiet hours skip. The lane comes from
  `inner_voice.json` `need_lane` (`:1016`). Growth routes to pursuit if the focus goal is
  "solitude-actionable" (`:1028-1047`). Stimulation routes to a pursuit search-errand or a staged
  activity (research/watch/write/listen) (`:1054-1097`). Anything else becomes a lane-shaped prompt
  (`_lane_wake` `:172-190`, e.g. connection: "reach out like a housemate — one warm, true thing";
  the frustration branch "say so to Ryan", `:198-205`), prefixed by the mood stance (`:1103-1106`).
  It POSTs `kind="iv_proposal"` when the IV proposer is on, else `proactive` (`:1115-1120`).
- **Reach-out budget.** A "raise" with Ryan spends a ~20 h budget only when the gate was open and
  the turn engaged (`reach_out_open` `:830-851`, `REACH_OUT_COOLDOWN_H=20`), with 30-min spacing
  after a ritual beat (`reachy_common.py:131`). Voiced-deferral: on the IV path the budget and
  ritual honor are booked as pending and resolved only if a later deliver turn actually spoke
  (`:854-953`). The self-block "good moment to share" hint fails closed (`ARCHITECTURE.md:460-465`).
- **Engagement fold-in.** An autonomous turn that spoke or proposed calls `mood.py mark-engaged`
  (boredom relief) (`brain/reachyd/turn/wake.py:93-104`).
- **Wired/live.** Yes (scheduler entry plus code). `c2` gradient and `pursuit` routing are
  knob-gated (`_c2_gradient_on`, `_pursuit_on`).

### 1.8 Homeostatic needs (Connection / Stimulation / Growth)

- **Intent.** Arch §4.2: three needs, "each a pure function of the ledgers, recomputed fresh every
  tick". The most-starved need elects a lane. Needs contribute `need_gain`, lane-matched. "Growth is
  deliberately gate-inert."
- **Implementation.** `workspace-engines/scripts/drives.py:1-40`: `social` (presence-weighted time
  since exchange: full at 120 min, absent ×0.5, deep_focus ×0.25), `restless` (boredom ramp
  75→210 min) and `competence` (days since genuine progress, full at 1.5 days). No 'rest' drive
  ("restless drives action; I don't want a rest drive that suppresses it"). The IV computes the lane
  each tick above the presence gate (`inner_voice.py:3620-3630`). The lane feeds `proactive-tick`,
  and the need level feeds `g_need` in `resolve()`.
- **Wired/live.** Yes.

### 1.9 Mood and emotion (expressing emotion)

- **Intent.** Arch §4.1: a slow valence/arousal core affect with a circadian baseline, plus
  **emotion episodes** (one of 11 tags) that "flare and decay". A stance vector (readiness,
  approach, warmth, talkativeness) is derived. §4: its influence flows through "*coloring* ...
  and *gain*". "Feelings never fire behavior directly."
- **Implementation.** `workspace-engines/scripts/mood.py` (tunables `:29-60`), `mood-tick */15`,
  `mood-rebalance` 4×/day (`jobs.yaml:34-38, 120-124`). Sources of emotion: presence arrival
  presets (`presence.py:1880-1927`); the S1 **feel** tier → `mood.py emotion --tag ...`
  (`inner_voice.py:3299-3306`, drive→tag map `route.py:608-613`); a directed-bid emote-back
  `affectionate 0.4` (`:3874-3879`); a replay residue; Becoming's nightly carry-over.
- **Path to the body.** (1) **Text coloring**: the `Mood:` / `Stance:` lines in `## Self (live)`
  tell FAST "open with that `[EMOTION:x]`" (robot prompt `AGENTS.md:74-76`). The tag rides
  `assistant_delta` → robot `EmotionState` bump → `EmotionVoice` (`motion/manager.py:13-15`). FAST is
  told to use `[EMOTION:*]` "very often" (`AGENTS.md:52`), and `[DANCE:*]` sparingly. (2) **Ambient
  idle posture** (`MoodVoice`, brain `mood` frame): built but **disabled** (`REACHYD_MOODPUSH=0`,
  robot README `:109-115`, `AGENTS.md:157-158`; code default ON at `turn/prosody.py:48-52`). (3)
  Mood → TTS prosody is inert under cortex TTS (robot README `:98-107`).
- **Consequence.** An S1 "feel" or a presence emotion episode changes mood state only. It reaches
  the body only when FAST next speaks, through tags, because the ambient mood push is off.
- **Wired/live.** The mood engine and tags are live. The MoodVoice idle posture is off.

### 1.10 Rest / doze (autonomous sleep and waking)

- **Intent.** Arch §4.5: a wakefulness scalar `W` "decays on a time constant (faster at night),
  producing a continuous **depth** gradient ... damps the gate, slumps the body ... and at full
  depth engages the **name-gate**." The robot "can also *choose* to doze via its `rest` tool."
- **Implementation.** `brain/reachyd/turn/rest.py:1-49`. Reset tiers: EARLY (voice/web/presence),
  LATE (a run that spoke: "the IV waking itself"), STIR (overheard speech). The name-gate is in
  `engine.py:519-541`. It feeds `W_RESTING` in the gate (`route.py:55-61`). Robot: the `rest`
  frame → `RestingVoice`, breathing depth, eyes dim/off (`robot/src/rrrobot/main.py:661-674`).
  The S1 daemon writes doze and wake moments (`inner_voice.py:3561-3590`).
- **Gating.** `rest_enabled` (code default False, `rest.py:34`; **live true**, `AGENTS.md:134-140`),
  `rest_tau_min` live 15, `rest_night_mult` 5. Robot side: `REST_ENABLED` (default true,
  `robot/src/rrrobot/config.py:515`).
- **Wired/live.** Yes.

### 1.11 Pursuit: a private life with hands and no mouth (pursuing curiosity and goals alone)

- **Intent.** Arch §6.2: "a tool-capable sibling of the Inner Voice with the *opposite* asymmetry:
  it can search the web, read, and act through one dispatcher (`pursuit_ops`), but it is silent by
  mechanism ... its only path to speech is spooling a single rate-limited 'share' proposal". "A
  real accomplishment discharges the Stimulation need exactly like a conversation would." Trace
  "An afternoon alone" (`:270`).
- **Implementation.** Callers are `proactive-tick._fire_pursuit` (`:695-705`) and the S1
  look-errand (`inner_voice.py:1819-1873`). `/v1/wake kind=pursuit` → `_pursuit_accept`
  (`app.py:565-593`), always on session `reachy-pursuit` (`:597`), fire-and-forget (`:613-617`).
  Engine: a silent terminal `_route_pursuit` (`engine.py:1445-1482`) with an emit-leak guard
  (`:1421-1425`). Contract `PURSUIT_FRAME` (`brain/reachyd/turn/pursuit.py:45-82`), with verbs
  `curiosity_resolve/progress`, `goals_progress`, `pursuit_note`, `no_actionable_work`,
  `play_solo/stop_solo`, `write_artifact`, `thing_note` and `curiosity_convert_ask`
  (`brain/reachyd/tools/pursuit.py:32`). A `SHARE:` line becomes a `share-thought` proposal, rate
  limited to 1/24 h (`pursuit.py:95-132`; `engine.py:1459-1469`). An accepted fire stamps
  `need_served[lane]` (`proactive-tick.py:1036-1040`).
- **Gating.** `pursuit_accept` (`pursuit.py:263-281`): knob `pursuit_enabled` (code default FALSE,
  `:189-199`; "the deployed knob file ships it true"), one at a time, voice priority (no voice
  turn in 120 s; an arriving voice turn tears a pursuit down, `engine.py:1805-1815`), subscription
  pool utilization ≤0.75, and ≥1.2 GB free RAM. Look-errands are limited to ≤2 per day
  (`LOOK_ERRAND_MAX_PER_DAY`), once per curiosity, not during a live conversation, and only when
  the referent is actually in view (`inner_voice.py:1819-1873`). The look-errand only runs inside
  the `CURIOSITY_CREATE` block (`:3609-3610`, env `INNER_VOICE_CURIOSITY_CREATE`).
- **Solo music.** `roon solo-play` is locked in code to the office zone, volume 8, 17:00–22:00
  (`workspace-engines/skills/roon/scripts/roon_cli.py:667-707`).
- **Wired/live.** Yes (`AGENTS.md:110` lists the pursuit proc as live, lazy spawn). History
  2026-07-15 shows a pursuit incident traced to a hand-synthesized smoke test, not the live path
  (`AGENTS.md:316-318`).

### 1.12 Curiosity: noticing, wondering, pursuing

- **Intent.** Arch §5.2: an intake queue of real open questions in three budgeted tiers. They
  resolve "by search, by looking, by observing, or by asking Ryan", with provenance.
- **Implementation.** Store and CLI `workspace-engines/scripts/curiosity.py`. Live creation: after
  an S1 note or act with salience ≥ floor, `model.compose_curiosity` → `curiosity add --ephemeral`
  (`inner_voice.py:4177-4211`; cooldown 90 s per attempt, 20 min per create; floor
  `IV_CURIOSITY_FLOOR` default 4, plist 3). **Opportunity scan**: a fresh event matching an open
  curiosity's trigger adds `BIND_BONUS` pressure and carries the question into the wake
  (`:3752-3763, 3999-4001`). Other sources: activity novelty (`jobs.yaml:159-163`), rhythm
  deviations (`rhythm_mint`) and the nightly Becoming. Pursuit resolves questions (1.11). An
  "ask Ryan" curiosity is armed as an arrival intention (see 1.14).
- **Gating.** `INNER_VOICE_CURIOSITY_CREATE=1` (env; `inner_voice.py:73`). Opportunity refractory
  per curiosity. A "curiosity ask" is ≤1 per 24 h and must pass guest suppression plus confirmed
  identity (`_curiosity_ask_prefire` `:2780`, `:4016-4026`; arch §5.3).
- **Wired/live.** Yes (curiosity floor 3 is set in the plist per `AGENTS.md:78`, which implies
  CREATE is on).

### 1.13 Goals: plans with a concrete next step

- **Intent.** Arch §5.1: "Every goal's **next step must be a concrete revisit cue** ... a **project
  goal can only close on a real artifact**". Raising a goal with Ryan "is gated behind an explicit
  good-moment hint plus bright mood".
- **Implementation.** `workspace-engines/scripts/goals.py` (CLI), nightly `integrate_goals` in
  `becoming.py:689`. It drives action via the growth lane → pursuit `goals_progress`, the IV
  self-effect `GOAL <id> done`, and `goal_intentions` (next steps with a live trigger armed as
  intentions, `becoming.py:1215`; play/say/look whitelist, evening/present bound for play
  `inner_voice.py:4027-4043`).
- **Wired/live.** Yes (AGENTS.md open items note one failed `integrate_goals` model call on
  07-15; `AGENTS.md:308-309`).

### 1.14 Intentions: prospective memory ("when X happens, do Y")

- **Intent.** Arch §5.3: deferred conditional actions fired by a deterministic scanner, with a
  "firing-safety contract". Self-formed or relational intentions are a passive note, except for
  plans Ryan stated himself (speaker-verified), which may be asked back in his own words.
- **Implementation.** Store `intentions.py`; scanner `_match_intention` (`inner_voice.py:2496`);
  carriage into the wake is gated at `:4011-4050`; `intentions fired` is stamped after the act
  (`:4163-4176`). The wake text has an "Ask him about it, grounded in his words" variant
  (`:3346-3360`). The nightly arm sources are `integrate_self_intentions`, `integrate_ask_arms`
  and `integrate_goal_intentions` (`becoming.py:1181-1260`).
- **Gating.** Knob `intentions_fire` (default True, `inner_voice.py:499-502`). Firing is subject
  to the deep-night floor and the same gate. An unknown actor never fires. One carrier per wake.
  The refractory is stamped before firing.
- **Wired/live.** Yes (history rev 11.10: "fires end-to-end").

### 1.15 Rituals: learned recurring social beats

- **Intent.** Arch §5.4: "grows recurring social beats — the morning greeting, the welcome-back —
  from *observed* arrival patterns, not authorship." It fires on a "recurring social occasion that
  has earned itself."
- **Implementation.** `rituals.claim_due` is called first on each proactive tick
  (`proactive-tick.py:985`; `rituals.py:558-592`). It is recognised and minted nightly in Becoming
  `integrate_rituals` (`becoming.py:1156`; the old separate job is decommissioned, `jobs.yaml:85-86`).
  It is fired as `shape_hint="ritual-beat"` through the IV (`proactive-tick.py:1115-1120`) with the
  ritual directive (`iv_proposal.py:99-103`). Honor is a claim/honor/revert transaction
  (`rituals.py:595`).
- **Gating.** Not in quiet hours. Never while a ritual proposal is still spooled. A recent-beat
  spacing applies. A beat that keeps being claimed but never spoken "starves and fades".
- **Wired/live.** Yes.

### 1.16 Directed bids and cross-modal binds (reacting to gestures and to things someone said)

- **Intent.** When someone makes a gesture at the robot while gazing at it, that counts as being
  addressed. When an object event fulfils something Ryan said earlier, that is "a thread may have
  just closed".
- **Implementation.** `_directed_bid` (`inner_voice.py:1911`) with debounce (`:3771-3784`) lifts
  private-moment and deep-night (`:3866-3879`). Bind: `R.match_intent` against the ledger of
  intents extracted from speech (`:3725-3749`), then an optional vision-confirm (`:3983-3988`).
  The robot prompt says a directed bid must be met (`workspace-engines/AGENTS.md:182`).
- **Gating.** `iv_directed_refractory_s` 45 s. Intent TTL 20 min (`route.py:133`). The bind is
  exempt from the deep_focus hold.
- **Wired/live.** Yes.

### 1.17 Idle cognition: reflecting, "dreaming", planning in the background (Loom, Reverie, Replay, Preoccupation, Hypothesis Ledger)

- **Intent.** Arch §7.4: "Between moments ... a second loop mints reflection rather than reaction:
  **Loom** (realizations about patterns in the lived record), **Reverie** (imagined-future
  wishes), **Replay** (counterfactual residue ...), **Preoccupation** (a standing concern ...), and
  a **Hypothesis ledger**". These are tagged reflective "so they can never masquerade as lived
  ground."
- **Implementation.** Called every tick above the presence gate (`inner_voice.py:3633-3639`)
  through the generic `_maybe_run` (`:748`). Loom mints realizations and arms `loom-*` curiosities
  that the opportunity scanner voices when the theme recurs (`:523-534`, cap 4, per-object
  refractory 3 h). Reverie arms `reverie-*` wishes (cap 3). Replay leaves a mood residue plus priors
  (store `replay.py`). Preoccupation adds an "ON MY MIND:" brief line and also arms
  `preoccupation-*` asks (refractory 6 h, TTL 2 days, `:546-558`; store `preoccupation.py`, max 2
  alive). Beliefs is a deterministic Beta tally, note-only (`beliefs.py`). Writeback: a realization
  folds back as a moment **only if FAST actually voiced it** (`:563-571, 1127`). The Reverie
  prompt calls it "daydreaming a little" (`inner_voice_model.py:807`).
- **Gating.** Knobs `iv_loom_enabled`, `iv_reverie_enabled`, `iv_counterfactual_replay`,
  `iv_preoccupation`, `iv_hypothesis_ledger`: **all code default False** (`inner_voice.py:452-477`).
  The Loom build note says it is live "behind `iv_loom_enabled` (ON)"
  (`docs/build-notes/loom-build-plan-2026-06-29.md:131`). History 2026-06-30 says the other four
  are "All behind default-OFF knobs, note-only". The architecture doc (§7.4) presents all five
  without a BUILT-OFF marker.
- **Wired/live.** All five are wired in code. Loom is documented live. For the other four, their
  live state depends on `vision_knobs.json`, which is not in the repo; the doc of record implies
  live and the changelog says they shipped default-off. **Unverifiable here.**
- **On "dreaming"** specifically: OpenClaw's `memory-core` "dreams" were a host feature that went
  away in the reachyd migration. `DREAMS.md` was "demoted to flavor" (history `:113`) and is read
  only as heavily discounted "poetic flavor" by `interests-update.py:225-229`. The robot prompt
  still mentions a "dream diary" as faint flavor (`workspace-engines/AGENTS.md:144`), and its
  line `:17` about `memory-core` (dreams) is an OpenClaw-era leftover. No dreaming mechanism
  remains in reachyd. What replaced it is Becoming plus the idle cognition above.

### 1.18 Nightly Becoming: consolidation and planning for tomorrow

- **Intent.** Arch §7.3: "At 03:15 the day gets comprehended **once** ... Then fourteen faculties
  integrate from that shared digest in a fixed order". Trace §9 `03:15`: "Two ask-curiosities get
  armed for the morning arrival."
- **Implementation.** `jobs.yaml:100-105` (`after: [opinions, daily-digest]`, coalesce,
  `--yesterday`). The order is `RUN_ORDER` (`becoming.py:1288`): lived, mood, interests, goals,
  curiosity, ask_arms, relationships, promote_unconfirmed, rituals, intents, episodic, concepts,
  self_intentions, goal_intentions. It makes one model call through `/v1/complete_json` (the Opus
  one-shot tier).
- **Wired/live.** Yes (and the history says `becoming_concepts` model calls were failing around
  07-13/15, `AGENTS.md:299-301`).

### 1.19 Weekly Reflect (self-authored identity) and Eras

- **Intent.** Arch §7.5: "`SOUL.md` is **self-authored under a fixed floor**: a weekly reflection
  pass rewrites the identity portion from what the robot actually lived, while a human-owned
  safety-floor block is byte-guarded". `reflect.py:1-12`: E1 portrait, E2 drift audit → a
  `Realign:` nudge in the Self block ("VALUES ARE NEVER AUTO-EDITED").
- **Implementation.** `jobs.yaml:126-136` (`reflect` Sun 23:50, `eras-weekly` Sun 23:40); `eras.py` (chapters by thread heat).
- **Wired/live.** Yes (eras shadow knob collapsed live 2026-07-15, `AGENTS.md:142-143`).

### 1.20 Correspondence: a nightly written note to Ryan

- **Intent.** `correspond.py:1-21`: "the asynchronous-agency channel ... A written note costs Ryan
  nothing at the moment of production". Must cite ≥2 offered candidate ids or it is dropped. It is
  mentioned once on a connection wake (`proactive-tick.py:100-170`) and pointed to at ritual-beat
  delivery.
- **Gating.** `correspond_enabled` knob (absent/false → exit 0).
- **Wired.** Yes (`jobs.yaml:107-112`, after becoming). Live state depends on the knob; not stated in `AGENTS.md` §6.

### 1.21 Soma (interoception) and rhythm/prediction (felt surprise)

- **Soma** (`soma.py:1-20`, `soma-tick` */10): seven vitals. It "touches cognition" only by admitting
  first-person moments on debounced transitions ("my eyes went dark a while ago") and a `Body:`
  line. Live; the knob was collapsed 2026-07-15.
- **Rhythm** (`rhythm.py:1-27`): a nightly fold (`rhythm-fold` 04:45) plus a live comparator from the
  IV tick (`inner_voice.py:3550-3556`) → EXPECTED-BUT-NOT brief lines. Deviations that recur on ≥3
  days mint curiosities (`rhythm_mint` live true).
- **Predict** (`predict.py:1-17`, */5): closed-vocabulary forecasts scored against a null; only
  surprise surfaces. `predict_consume` has code default False and is live true (`AGENTS.md:154`).
- These do not act on their own. They feed the brief and the Self block.

### 1.22 Body reflexes on the robot (moving and looking without the brain)

`robot/src/rrrobot/motion/manager.py` (47 Hz, voices at `:61-77`) and `camera_worker.py`:
- **Face tracking / gaze** (`AttentionVoice`, `voices.py:1222`): always on (`ENABLE_FACE_TRACKING`
  default true, `config.py:110`). The tracker in use is Coral (`AGENTS.md:245-246`).
- **Idle scan**: when no face is present, a calm hold, then after 30 s of no-face "random-target
  saccades" around the room (`camera_worker.py:169-189, 545-568`).
- **Breathing** (`BreathingVoice`), whose depth is modulated by rest.
- **DoA turn** (`DirectedTurnVoice`, `voices.py:1475-1493`): a turn toward an off-axis sound source.
- **Motion interest** (`MotionReactionVoice`, `voices.py:1374`; `motion_react.py`): "purely
  aesthetic, default-OFF" (`MOTION_REACT_ENABLED` default false, `config.py:531`).
- **Touch**: a double-bump detector, which toggles mute (`touch.py:1-25`; `TOUCH_BUMP_ENABLED`
  default true).
- **Gray-zone perk**: a borderline utterance gives a curious perk instead of an answer (`main.py:683-686`).
- **Sounds**: a thinking loop, filler chirps, face-lock cue and tool-call floppy chirp (robot README `:70-80`).
- **Brain-driven**: the `[EMOTION]/[LOOK]/[DANCE]/[FACE_TRACKING]/[STOP]` tags (robot README
  `:58-68`), including `[LOOK:<object>]` to remembered off-camera objects (spatial memory, arch §2.1).
- **Wired/live.** Yes, except MotionReaction (default off) and MoodVoice (brain push disabled).

### 1.23 Not wired, or deliberately off, per the docs

- **Acting directly on SEV scene events: BUILT-OFF** (arch §2.2 `:48`; `sev_consume` false,
  `AGENTS.md:154`). SEV only informs the brief and binds.
- **Ambient audio (earshot)**: capture and service are live, but "the consumption seam is unwired —
  detected events land in a ledger and nothing reaches cognition yet" (arch §2.5 `:63`).
- **MoodVoice ambient posture**: disabled (1.9).
- **The W2 attention loop** was retired 2026-06-16. **The situational read (Tier 0.5)** was deleted
  2026-06-11 for confabulating (history `:123`).
- **Voice-enroll wake pinning**: removed with the voice-id stack (`ARCHITECTURE.md:576-580`).
- The prediction engine's docstring says it "Runs DARK" (`predict.py:8-11`), but the history (rev
  11.4) and `AGENTS.md` say it is consumed live.

---

## 2. Cross-cutting safety and "honesty" structure (why emergence is kept bounded)

- **One mouth.** Only FAST speaks. IV and pursuit have their tool surfaces probed at spawn and fail
  closed (`providers/ro_assert.py`; `resident._RO_DISALLOWED`). Trap: every CLI update that adds a
  builtin can silence the proposer (`AGENTS.md:226-230`).
- **Gradients, plus a few hard backstops**: deep night 02–06, live call, private moment
  (`route.py:345-370`). Quiet hours 01–07 are only a soft damper.
- **Budgets expressed as back-pressure rather than caps**: recency damper, told-silent, rebuff
  stretch (`rebuff_recover_mult`), Watcher unmet-decay (≈2–3 asks/day worst case,
  `route.py:84-89`), ~20 h reach-out budget, share ≤1/24 h, curiosity-ask ≤1/24 h, look-errand
  ≤2/day, absent daily cap of 10 as a "safety backstop".
- **Firewalls** (arch §8): the reflective sources (`REFLECTIVE_SOURCES`: loom/reverie/replay/
  preoccupation/belief/contradiction/reflection/pursuit, `reachy_common.py:47-48`) are excluded from lived ground and concept-taste. Voiced
  writeback only. Persist-inversion (an unspoken draft never enters history). Echo cut.
- **Voice admission gates** (engine): the empty-room presence gate (`engine.py:83-121`, fail-open
  when blind), the rest name-gate (`:519-541`) and the group floor (`floor.py:1-17`; knob
  `floor_enabled`, code default off, live true, `AGENTS.md:134-136`).

---

## 3. Doc/code drift noted during the read

- `service/SERVICE_SPEC.md` and `service/PRESENCE.md` describe OpenClaw-era wakes (`openclaw system
  event`, `wake-agent.mjs`, per-track backoff). The code uses reachyd `/v1/wake` with a
  dwell-once anon wake (`presence.py:1955-1970`).
- The docstring of `inner_voice_route.py:9` still lists a daily-cap gate, which was removed.
- `inner_voice.py:4-6` docstring says "local Qwen3.5-4B", and `:1-10` mentions an MLX venv. Per
  `AGENTS.md` the appraiser actually uses the cortex gateway.
- `workspace-engines/AGENTS.md:17` (the robot's own prompt) still names OpenClaw background
  systems (`lossless-claw`, `memory-core` dreams).
- `predict.py` docstring "Runs DARK" vs the live `predict_consume` true.
- `iv_glance`, `iv_watcher`, `rest_enabled`, `floor_enabled`, `bid_enabled` and `pursuit_enabled`
  all default OFF in code and are ON live per `AGENTS.md` (the "code defaults LIE" warning).
