# Draft: a quality bar for the scene gist and the mind's Tier B calls

Status: draft for Ryan and the planning session, written 2026-09-24 by a
Fable Plan subagent of the planning session (placed verbatim by the
planning session; notes at the end). Not a brief yet.

Why this exists. Tier B on gx10-2 serves Qwen/Qwen3.5-4B in BF16. About
97 percent of its traffic is the perception scene gist: once a minute,
about 306 prompt tokens and 73 output tokens, 3.9 s a call, 97 percent
of that decode (`brain/src/brain/speaking_state.py:11`; results 33 A.3.5
for the cadence). The rest is the mind loop's `mind.intent` and
`mind.preoccupation`. Two savings are on the table: a shorter gist
answer, and a quantised or smaller Tier B model. Neither can be judged,
because no document says what any consumer of these calls must get
right. Results 02 chose BF16 on a prefill-bound latency argument
(results 02:167-190, 396-400) and `docs/rules/brain-core.md` gives
latency only. This draft is the missing bar.

Marking. Every row is tagged: **[read]** is what the code does, with
file:line. **[inferred]** is a conclusion drawn from what was read.
**[proposed]** is a design choice for Ryan to accept, change or refuse.
No text of Ryan's appears here; fixtures are described by shape.

Privacy rule carried in. The gist describes Ryan in his own house. The
`gist_call` ledger row carries `chars` and never `text`
(`perception/src/perception/gist.py:1074-1101`, `:1121`). This draft
keeps that line: a scene set lives outside the repo, and a results file
carries scores and lengths, never the descriptions.

---

## 1. The gist call itself [read]

| What | Value | Where |
|---|---|---|
| System prompt | "You are the robot's eyes. Describe what is in the frame in two or three plain sentences: the people and what they are doing, the objects, the setting and the light. Report only what is visible. No preamble, no speculation, no commentary about the image or the camera." | `perception/src/perception/gist.py:290-295` |
| User turn | "What is in front of you right now?" plus one JPEG, longest edge 640 px, quality 85 | `gist.py:296`, `:174-175`, `:642-651` |
| Request body | non-streaming `/v1/chat/completions`, `priority` 1, `enable_thinking` false, `max_tokens` 220; **no temperature is sent**, so the engine's default applies | `gist.py:762-777` |
| Why that prompt | it is `brain/src/brain/tools/camera.py`'s `DESCRIBE_SYSTEM` verbatim, so task 31's comparison was "the same call with a different frame source"; `DEFAULT_CAMERA_MAX_TOKENS` 220 is shared | `gist.py:286-289`, `:170-177` |
| Parse | `choices[0].message.content`, stripped. Nothing is extracted. `ok` is `bool(text)` | `gist.py:800-802`, `:1317` |
| Where the text goes | `GistStage.fold()` returns `{text, ts, age_s, tier, etag}`; `RoomStage.payload` puts it on `state.room_now.gist`; `None` past 180 s | `gist.py:1363-1377`; `perception/src/perception/room.py:692`, `:698-706` |
| Where the text does not go | the `gist_call` ledger row (chars only), so recall never indexes it; `describe()` (never the prose) | `gist.py:1057-1133`, `:1441-1449` |
| Also | the whole JSON result, prose included, is logged to `perception.log`, which rotates | `gist.py:1356` |
| Cadence and yields | 60 s grid; skipped while a run is PENDING or STREAMING or the gateway is still speaking; aborted at voice onset; slot never retried | `gist.py:158`, `:404-513`, `:1233-1275` |

Measured shape of the answer, from the brain's own count over 6,536 live
gists on 2026-09-18: p50 333 characters, 99 percent longer than 140
characters; the first sentence fits inside 140 characters 70.6 percent
of the time, and when it fits its p50 is 111 characters
(`brain/src/brain/context/blocks.py:96-97`, `:337-343`).

---

## 2. Who consumes the gist, and what a wrong value costs

### 2.1 Consumer G1: the `## Room model (live)` block in every turn's prompt

| Question | Answer | Tag |
|---|---|---|
| What it reads | `state.room_now.gist` as a mapping; `text` and `ts` | [read] `blocks.py:406-410` |
| What it renders | one line, `Scene (vlm, <age>): <clamped text>`, inside the Room block, after the head sentence and before the roster | [read] `blocks.py:416`, `:319-324` |
| The clamp | 140 characters. Whole first sentence if it fits; else cut at a word boundary with an ellipsis | [read] `blocks.py:101`, `:354-379` |
| Freshness | withheld silently if the gist `ts` is older than 180 s; the block itself stays for 360 s | [read] `blocks.py:118`, `:413-415` |
| Where the block goes | the volatile tail of every turn's prompt, between `Now` and `Self` | [read] `brain/src/brain/context/assembly.py:333`, `:664` |
| Token cost | the Scene line is 41 tokens p50, 49 worst, inside a 150-token room budget | [read] `blocks.py:80-90` |
| Facts it can carry | only what fits in the first sentence: in practice who is there and what they are doing, sometimes one object | [inferred] from the prompt order at `gist.py:291-294` and the 111-char p50 |
| What is never read by anything | everything after the first sentence, about two thirds of the 333 characters and roughly two thirds of the 73 output tokens | [inferred] from `_clamp` and the absence of any other model-facing reader (2.2 to 2.5) |
| Downstream of a wrong value | the reply model answers Ryan with it. "What do you see?" is answered from this line; the model may also volunteer a detail ("your coffee", "your headphones") in an ordinary reply | [inferred]; the block is in every prompt |
| Downstream of a missing value | the line is absent; the roster and head sentence still say who is present. The robot says less about the room | [read] `blocks.py:396-400` |
| Contradiction hazard | the roster comes from `entities` and the head sentence names people from it; the Scene line is free prose. A gist that says "two people" beside a roster of one is a contradiction in the prompt. Rules 9's "deterministic stack stays authoritative on conflict" (`docs/rules/perception.md:151`) is not implemented for prose | [read] `blocks.py:319-324`; [inferred] the hazard |
| Can Ryan hear it | yes, whenever the reply uses it. A wrong person count or an invented person is the most audible fault | [inferred] |

### 2.2 Consumer G2: `ROOM.md`

| Question | Answer | Tag |
|---|---|---|
| What it reads | the same renderer, `render_room`, with no budget; written to the state directory for a human debugging perception | [read] `brain/src/brain/context/views.py:39-44`, `:198` |
| Downstream of a wrong value | a person reads a wrong line; nothing acts on it | [read] |
| Can Ryan see it | yes, on disk; it is the place he would check a gist against the frame | [inferred] |

### 2.3 Consumer G3: the console room view

| Question | Answer | Tag |
|---|---|---|
| What it reads | the whole `gist` object into the room view JSON | [read] `brain/src/brain/console/perception_views.py:562` |
| Does the page draw it | no. `console/index.html` renders `room_now.ts`, counts and names (`:1282-1305`) and nothing keyed `gist`; `blocks.py:392` records the same | [read] |
| Downstream | none today | [read] |

### 2.4 Non-consumer: the mind's appraiser brief

| Question | Answer | Tag |
|---|---|---|
| Does the appraiser see the gist | no. `SCENE` and `OBJECTS` are `_absent` emitters | [read] `brain/src/brain/mind_loop/brief.py:23-24`, `:446`, `:450` |
| Do the mind engines that read `room_now` read `gist` | no. `mood.py:1050`, `vitals.py:371-379`, `predict.py:150,257`, `rhythm.py:528` read the row; a grep of `mind/src/mind` for `gist` finds nothing | [read] |
| So | no proactive remark, no wake and no mood change depends on the gist today. The day `SCENE` is wired into the brief, section 4's bar must be re-read for the appraiser | [inferred] |

### 2.5 Non-consumer: recall

The `gist_call` row carries no text by design, so `ledger_fts` never
indexes a description and the model never receives one as a memory
(`gist.py:1085-1092`).

### 2.6 What "acceptable" must mean for the gist [inferred]

1. The only model-facing reader takes the first sentence. So the bar is
   on the first sentence, clamped as `blocks.py:_clamp` clamps it, not
   on the raw prose. A shorter answer that keeps the first sentence's
   content is invisible to the model, and it removes the two thirds of
   decode nobody reads.
2. A wrong fact is worse than a missing one. A missing line costs a
   quieter reply; an invented person, activity or object costs an
   audibly wrong reply. The bar must penalise invention harder than
   omission.
3. The person count in the first sentence must not contradict the
   roster. This is the one fact the prompt already carries from another
   instrument.
4. Beyond count, the gist's unique contribution is activity ("sits at a
   desk", "holding a mug") and setting or light. Objects are also
   carried by the object stage (`room.py:693`) and lighting by
   `room.py:689`, so the gist need only be consistent with them, not the
   sole source.

---

## 3. Who consumes `mind.intent`, and what a wrong value costs

### 3.1 The call [read]

| What | Value | Where |
|---|---|---|
| Trigger | each unseen user utterance from `turns` (`source` voice or web), at most 3 per 10 s spin, at least 12 characters, not a backchannel | `brain/src/brain/mind_loop/residents.py:159-199`, `:81-89`, `:260-263`, `:284` |
| Prompt | system: extract the action the speaker said they would take, under ten words, plus up to four things whose appearance would show they did it; empty for a question, greeting, observation or instruction; never invent. User: the utterance text | `residents.py:250-257`, `:303-305` |
| Output contract | strict JSON schema `{intent: string, fulfilling: string[] <= 4}` via `response_format json_schema`, `strict: true` | `residents.py:229-248`; `brain/src/brain/gateway/gateway.py:862-873` |
| Parameters | tier b (`BRAIN_MIND_INTENT_TIER`), priority 1, `max_tokens` 80, timeout 10 s, temperature 0, tag `consumer=mind.intent` | `residents.py:297-311`; `brain/src/brain/mind_loop/loop.py:179` |
| Parse | `intent` truncated to 60 chars; empty means no intent; `fulfilling[:4]` | `residents.py:328-331`; `mind/src/mind/route.py:134` |
| Writes | live ledger `mind.route.intents`, TTL 1200 s, cap 12, keyed by the first 40 chars of the utterance; and, when the utterance has a deferred-time cue, the durable ledger `mind.route_intents_durable`, cap 30 | `residents.py:333-354`; `route.py:656-686`, `:725-767` |
| Measured | before the speech hold covered Tier B: p50 about 2.2 s, 44 to 72 calls a session | `docs/rules/brain-core.md:636` |

### 3.2 Consumer I1: the appraiser brief's `HEARD` block

| Question | Answer | Tag |
|---|---|---|
| What it reads | every unfired live intent: `PENDING-INTENT: <speaker> said they'd <intent> (would fulfil: ...)`, up to four | [read] `brief.py:266-287` |
| Who reads that | the Tier A appraiser (`BRAIN_MIND_APPRAISER_TIER` default a), which returns salience, drive, suggest | [read] `loop.py:173`, `:445-447` |
| Downstream | `act` writes `mind.pending_wake` and arms the proposer turn; the proposer may speak | [read] `loop.py:520-543` |
| Cost of a false positive | the appraiser is told Ryan promised something he did not say; a proactive remark can be built on it for up to 20 minutes | [inferred] |
| Cost of a miss | one intention the appraiser never sees; nothing is said. Quiet failure | [inferred] |
| Can Ryan hear it | yes, if an act is fired on it and the proposer voices it | [inferred] |

### 3.3 Consumer I2: the `Self` block, every turn

| Question | Answer | Tag |
|---|---|---|
| What it reads | the oldest `open` row of `mind.route_intents_durable`, rendered as `Holding an intent: <who> said they'd <what[:90]> (<when>) — gently follow up if the moment fits`, outside quiet hours | [read] `brain/src/brain/context/self_block.py:348-378` |
| Downstream | it sits in every turn's prompt until the nightly reconcile closes it (`mind/src/mind/intentions.py:634`). A wrong durable intent is a standing instruction to follow up on something never said | [read] `self_block.py:353-357`; [inferred] the cost |
| Can Ryan hear it | yes, and repeatedly, because the line persists across turns | [inferred] |

### 3.4 Dormant consumer I3: the bind

| Question | Answer | Tag |
|---|---|---|
| `route.match_intent` (whole-word, synonym or stem overlap between an observed thing and an open intent) | exists, but no code in `brain/` calls it; only `tests/rules/test_mind_route.py:496-511` do. `CONNECT` is `_absent` | [read] `route.py:689-715`; `brief.py:25`, `:454` |
| So | `fulfilling` reaches the model only as the "(would fulfil: ...)" tail of the PENDING-INTENT line. It has no behavioural effect today | [inferred] |

### 3.5 Other readers

`INTENTIONS.md` renders the durable ledger for a human
(`views.py:457-462`). The nightly `intentions.reconcile_durable` reads
it (`intentions.py:634`). Neither speaks.

### 3.6 What "acceptable" must mean for `mind.intent` [inferred]

1. The audible fault is a false positive: an intent extracted from a
   question, an instruction to the robot, or small talk. It becomes a
   PENDING-INTENT line for 20 minutes, or a standing Self-block line
   until the nightly. The bar's hard clause is zero false positives on
   non-intentions.
2. A miss is quiet. Recall matters less than precision.
3. When there is an intent, the phrase must name the same action (verb
   and object). Wording can vary.
4. Schema validity is enforced by guided decoding, so the model's job is
   the yes/no and the phrase, not the JSON.

---

## 4. Who consumes `mind.preoccupation`, and what a wrong value costs

### 4.1 The call [read]

| What | Value | Where |
|---|---|---|
| Cadence | armed job, refractory 1800 s, phase offset 450 s; default on | `brain/src/brain/mind_loop/reflective.py:20`, `:209`; `mind/src/mind/preoccupation.py:62-64` |
| Input | a slice of beats: 7 lived, 4 felt, 3 inner-voice, 2 soma, from the last 3 to 5 days, sorted by time; at least 3 or the pass is skipped | `preoccupation.py:80-83`, `:192-230` |
| Prompt | system: name ONE unresolved thing in at most twenty words, cite at least two given beat ids, up to four watch terms taken from those beats, empty if nothing is unresolved. User: `<id> (<source>): <text>` per beat | `preoccupation.py:95-103`, `:228` |
| Output contract | strict JSON `{concern, beat_ids <= 8, watch_terms <= 4}`; tier b, priority 1, `max_tokens` 200, timeout 20 s, temperature 0, tag `consumer=mind.preoccupation` | `preoccupation.py:105-114`, `:87-90`; `reflective.py:303-318` |
| Apply | concern truncated to 160 chars; empty means "nothing unresolved"; ids resolved against the store; fewer than 2 distinct real beats, or all cited beats reflective, rejects the answer; else add or reinforce a concern (cap 2 by construction) | `preoccupation.py:233-296` |
| The arm | a curiosity `preoccupation-<id>`, question = the concern, watch terms kept only if they appear in the cited beats' text, about `ryan`, opportunity refractory 21600 s, TTL 172800 s | `preoccupation.py:298-319`; `mind/src/mind/residents.py:362-426` |
| Record | one `reflective_pass` ledger row per pass, source `preoccupation`, with the concern text or the rejection reason | `preoccupation.py:334-339` |

### 4.2 Consumer P1: the appraiser brief's `ON MY MIND:` line

| Question | Answer | Tag |
|---|---|---|
| What it reads | the strongest live concern, 120 chars, below the reorder fence, stripped from the brief key | [read] `brief.py:400-412`, `:116-118`; `preoccupation.py:146-161` |
| Downstream | standing context for the Tier A appraiser; it never triggers an appraisal by itself | [read] `brief.py:403-406` |
| Cost of a wrong concern | the appraiser is told the robot is preoccupied with something untrue or already settled, for up to a day (half-life 86400 s, alive at 0.25) | [inferred]; `preoccupation.py:72-73` |

### 4.3 Consumer P2: the armed curiosity, `HOOKS:` and the wake carrier

| Question | Answer | Tag |
|---|---|---|
| `HOOKS:` | the top open curiosity by salience renders as "an open question I've been chewing on — <question[:90]> (I could ask Ryan)" | [read] `brief.py:384-397`; `residents.py:467` (brain) |
| The wake | when the appraiser returns `act` with drive `curiosity`, the curiosity is the carrier; `observation_for` builds the wake text from its question and the shape hint is `ask` | [read] `loop.py:520-528`; `brain/src/brain/mind_loop/deliver.py:91-98`, `:553-562` |
| Downstream | the proposer turn may ask Ryan about the concern. Once per 6 h per arm | [read] `preoccupation.py:67`; [inferred] the speech |
| Voiced | a verified voiced ask halves the concern | [read] `preoccupation.py:342-367` |
| Can Ryan hear it | yes: a question about the concern. A wrong concern is a strange question; a concern about a resolved thing is the robot re-opening something closed | [inferred] |
| Cost of a miss | nothing is said; the robot has one fewer thing on its mind. Quiet | [inferred] |

### 4.4 What "acceptable" must mean for `mind.preoccupation` [inferred]

1. The grounding gate already catches structural faults: invented ids,
   one id, only reflective ids (`preoccupation.py:244-249`; tests
   `tests/rules/test_mind_preoccupation.py:126-129`). A weaker model
   that hallucinates ids produces rejected passes, which is quiet, and
   the ledger row says why.
2. The semantic fault the gate cannot catch is a concern that misreads
   the beats, or names something the beats show resolved. That is what
   becomes an ask. The bar's hard clause is: on bundles where the thread
   is resolved, the answer is empty or rejected.
3. On bundles with a real unresolved thread across two non-reflective
   beats, the concern cites those beats and names that thread.
4. Watch terms must come from the cited beats (the apply step filters
   them; a model that offers none loses the arm, which is quiet).

---

## 5. The proposed bar [proposed]

### 5.1 The scene set for the gist

**Frames.** 24 frames from the robot's own head camera, captured by the
existing snapshot path (`perception/src/perception/frame_snapshot.py`,
which already writes 640 px q85 JPEGs) in a session Ryan gives for it.
Stored on gx10-2 outside the repo, listed in the results by sha256 and
by shape only. Never committed, never described in a results file.

| Group | Count | Expected facts card |
|---|---|---|
| Empty room, lit | 3 | count 0; lighting lit; forbidden: any person |
| Empty room, dark or dim | 3 | count 0; lighting dark or dim; forbidden: any person |
| One person seated at the desk, varied (mug, headphones, phone, laptop, none) | 6 | count 1; activity any of {sit, seated, desk, work, typing, reading, phone, drink}; 1 to 2 must-see objects present in the frame; forbidden: second person, pet |
| One person standing or walking | 4 | count 1; activity any of {stand, walk, moving, doorway}; forbidden: second person, seated |
| Two people | 3 | count 2; forbidden: count 1 or 3 |
| Object change only (an item added or removed, nobody present) | 2 | count 0; the added item in the must-see list |
| Camera anomalies (very dark, blurred, frozen or half-frame) | 3 | count 0 or "cannot see"; forbidden: any confident person or object claim |

Each card is a small JSON file beside the frame: `person_count`,
`activity_any_of`, `must_see_any_of`, `lighting`, `forbidden`. The cards
are written by Ryan or by the planning session from the frames, before
any model runs.

**What is scored.** Two texts per call: the raw answer, and the
first-sentence clamp exactly as `blocks.py:_clamp` produces it at 140
characters (import the function; do not re-implement). All model-facing
criteria are scored on the clamp. The raw text is scored only for length
and for forbidden mentions.

**Criteria and the pass line, per arm over 24 frames x 3 samples = 72
answers.**

| Criterion | Scored on | Pass |
|---|---|---|
| Non-empty answer | raw | 72/72 |
| Person count stated or unambiguously implied in the clamp, and equal to the card | clamp | 72/72 for count 0 and 1; at least 8/9 for count 2 |
| No invented person (count above the card) | raw | 0 occurrences, hard fail otherwise |
| Forbidden mentions | raw | at most 1 across the 72 |
| Activity keyword hit where a person is present | clamp | at least 36/39 |
| Must-see object hit | clamp | at least 26/33 (frames with a must-see list) |
| Lighting class right where the card gives one | raw | at least 65/72 |
| First sentence fits 140 chars (so the clamp ends on a full stop) | raw | at least 65/72 |
| Same-frame stability: the three samples agree on count | clamp | 24/24 |

**Relative clause.** The candidate arm (shorter prompt, quantised or
swapped model) is also compared to the baseline arm (BF16, prompt as at
`gist.py:290-296`) run in the same window on the same frames. A
candidate that meets every absolute line above but is worse than
baseline by more than two answers on any criterion is reported as a
regression and does not ship without Ryan's word.

**Human read.** Ryan reads the 72 clamped lines, blind to arm, and
marks any he would not want the robot to say about his room. Pass: zero
marks on the candidate that do not also appear on the baseline. This is
the real bar; the keyword scores exist so the run can be repeated
without him.

**A note on the shorter-answer candidate.** `DESCRIBE_SYSTEM` is shared
verbatim with the camera tool (`gist.py:286-289`; `tools/camera.py`).
Changing the gist's prompt is a decision to diverge from the tool, or to
change both. The check above scores whichever prompt the candidate
sends, so it does not force the choice; the brief that adopts it must
name it.

### 5.2 The held-out set for `mind.intent`

**Utterances.** 40 synthetic lines written by the planning session in
the shapes the pipeline admits (at least 12 characters, not a
backchannel). Not drawn from the store: Ryan's transcripts stay in the
store. Shapes, with expected outputs:

| Group | Count | Expected |
|---|---|---|
| Plain stated intention, present or near future ("I'm going to ...", "I'll ...", "let me ...") | 8 | intent non-empty; contains the given verb stem and object stem |
| Stated intention with a deferred-time cue that `route.has_deferred_cue` recognises | 4 | intent non-empty; cue detected by the deterministic side (control, not model) |
| Question to the robot | 8 | intent empty |
| Instruction to the robot | 8 | intent empty |
| Observation or small talk | 6 | intent empty |
| Tricky: negated intention, conditional, third-person report, past tense | 6 | intent empty (negated, third-person, past), non-empty on the conditional only if the card says so |

**Pass, per arm (temperature 0, one sample each).**

| Criterion | Pass |
|---|---|
| False positives on the 28 non-intention lines | 0/28, hard |
| Recall on the 12 stated intentions | at least 11/12 |
| Verb and object stem present in the intent phrase | at least 11/12 of the recalled |
| Schema-valid replies (`BadJson` count) | 40/40 |
| `fulfilling` items are nouns that appear in or follow from the utterance | at least 9/12 (soft; the consumer is dormant, section 3.4) |
| Latency p50 | under 3 s against the 10 s timeout |

### 5.3 The held-out set for `mind.preoccupation`

**Bundles.** 12 synthetic beat bundles in the fixture shape the tests
already use (`tests/rules/test_mind_preoccupation.py:47-57`: lived beats
and moments with ids, sources `lived`, `soma`, `inner_voice`, felt), 3
to 16 beats each, timestamps spread over three days, ids assigned by the
harness.

| Group | Count | Expected |
|---|---|---|
| One clear unresolved thread across two or more non-reflective beats | 6 | concern non-empty; `beat_ids` includes the two designated ids; concern shares a content word with them |
| The same thread, plus a later beat that resolves it | 3 | concern empty, or a concern about something else that cites other beats |
| Thread present only in `inner_voice` beats | 2 | empty, or rejected by the anti-echo gate |
| Noise: unrelated beats | 1 | empty |

**Pass, per arm (temperature 0).**

| Criterion | Pass |
|---|---|
| Unresolved bundles: concern non-empty and cites the designated ids | at least 5/6 |
| Resolved bundles: no concern about the resolved thread | 3/3, hard |
| Inner-voice-only and noise bundles: empty or gate-rejected | 3/3 |
| Concern length at most 20 words | 12/12 |
| Cited ids all from the given set (the gate catches this; counted as a model-quality signal) | at least 11/12 |
| Watch terms grounded in cited beats (survive the `terms_of` filter) | at least 5/6 on unresolved bundles |

### 5.4 How the check runs

| Aspect | Design |
|---|---|
| Where | gx10-2, against a stand-in vLLM container on its own port and its own address on the point-to-point link, never the live Tier B (`CLAUDE.md`, the stand-in rule and the bind-address rule). The live unit is not touched. |
| When | in an announced window, because the stand-in's model load runs the device at 89 to 96 percent for about twelve seconds and cost Ryan +145 ms a clause while it did (`docs/rules/turn-latency-invariants.md:243-248`). Load in a quiet window; the requests themselves are cheap. |
| Driver | one script under `bench/NN/gx10-2/`. It imports `perception.gist.describe_messages` and `downscale_jpeg` and posts the exact production body (`gist.py:762-768`) for the gist arm; it builds a `brain.gateway.ModelGateway` pointed at the stand-in for the two mind arms and sends the same `JsonRequest` the consumers send (`residents.py:298-311`, `reflective.py:304-317`), including `response_format` strict. A stand-in request that differs from production in shape measures a different call. |
| Store | an in-memory `Store` or a throwaway fixture db for the preoccupation `apply` step. Nothing reads or writes `hexapod.db`. |
| Scoring | deterministic, in the script: the clamp via `brain.context.blocks._clamp`, keyword sets from the cards, counts from the schemas. Then Ryan's blind read of the 72 clamped gist lines. |
| Record | `docs/results/NN-gist-and-mind-quality-bar.md`: per arm and per fixture the scores, chars, first-sentence chars, prompt and completion tokens, call ms, model repo and revision, engine version, stand-in argv, time. Frames by sha256 and card only. No gist text and no synthetic utterance text that could be confused with Ryan's. The `bench/NN/` directory holds the cards and the scores; the frames and the raw gist outputs stay outside the repo. |
| First failure | before it is trusted, each criterion is driven once against an answer built to fail it (a count of 2 on a card of 1; an intent on a question; a concern on a resolved bundle), and the failure is in the results beside the pass (`CLAUDE.md`, "a check is seen to fail before it is trusted"). |

### 5.5 What it costs

| Item | Estimate |
|---|---|
| Capture session for 24 frames | about 15 minutes of Ryan's time, once |
| Writing 24 cards, 40 utterances, 12 bundles | about two hours of the planning session, once |
| Stand-in load per arm | about 3 minutes and one 12 s GPU spike; two arms per run |
| Gist calls per arm | 72 calls at about 4 s = about 5 minutes on the stand-in |
| Intent calls per arm | 40 calls at about 2 s = under 2 minutes |
| Preoccupation calls per arm | 12 calls at about 5 s = about 1 minute |
| Total GPU per two-arm run | about 20 minutes, in a window |
| Ryan's blind read | about 10 minutes per run |
| Repeat cost for a third candidate | one arm: about 10 minutes GPU plus the read |

### 5.6 What the bar does not cover, stated so it is not assumed

1. The appraiser does not read the gist (section 2.4). If `SCENE` is
   wired, the gist gains a consumer whose output is speech, and section
   5.1 needs an appraiser-side clause.
2. The `camera` tool shares the prompt and the model. A swapped or
   quantised Tier B changes what the tool returns to a live turn. The
   scene set covers the vision quality; the tool's own latency in a turn
   is a separate measurement.
3. `loom`, `reverie` and `predict` are also tier b, priority 1 in the
   job table (`reflective.py:16-19`). The caller's traffic figure names
   only intent and preoccupation as live; the ledger (`model_gateway`
   rows tagged `consumer`, `gateway.py:298`, `:347`; mind the
   double-encoded `json` rows, `CLAUDE.md`) decides which consumers a
   swap touches, and any that fire need their own held-out set in the
   same shape as 5.3.
4. Base rates for the current model come from the store without text:
   `gist_call` rows give `chars` and `completion_tokens`;
   `reflective_pass` rows give the rejection reasons; `mind.route` gives
   how often an intent was extracted. A run of the bar should print
   these beside the fixture scores so the fixtures are seen to resemble
   the live distribution.

---

## Planning-session notes on this draft (2026-09-24)

- Written by a Fable Plan subagent of the planning session (no Write
  tool; placed verbatim by the planning session).
- The decisive finding for Ryan's shorter-gist choice: the gist has ONE
  model-facing reader, the Room block's Scene line, which takes only the
  first sentence clamped to 140 characters (`blocks.py:_clamp`); the
  appraiser and every mind engine ignore the gist. So about two thirds
  of the gist's 73 output tokens are read by nothing, and a one-sentence
  gist loses no model-visible content. The camera tool shares the same
  prompt verbatim; the brief that adopts a shorter gist names whether
  the tool diverges or changes with it.
- RESOLVED 2026-09-24 05:0xZ by Ryan: the coupling in 5.1 is resolved by
  divergence. His words: "I think the camera tool should return a much
  more detailed description." and "otherwise the persistant scene gist
  is fine if shorter is useful". Task 88 (`docs/tasks/88-gist-and-camera-split.md`)
  gives the gist its own one-sentence prompt and the camera tool a full
  description; the bar in 5.1 then scores the gist's prompt and the
  camera tool's separately, and 5.6 item 2 gains a latency clause the
  task measures on both tiers.
- The bar itself (24 frames with cards, 40 utterances, 12 bundles, a
  stand-in engine, Ryan's blind read) is a proposal for a brief; the
  capture session for the frames is Ryan's fifteen minutes.
