# Task 43: sleeping, lifted whole — results

Box gx10-1 (the brain). Brief: `docs/tasks/43-sleeping.md`, written on Ryan's
**"I want feature parity"** (2026-09-18). Raw under `bench/43/gx10-1/`.

---

## Part A.0: the reconciliation, taken before any code

The brief and the v2 contract disagreed, and the disagreement was load-bearing: it decided
whether Ryan would *see* anything tonight. `docs/contracts/body-protocol-v2.md` §4.8 said the
rest frame **"parks no pose. That is `gaze.hold`'s job (4.10)"**, while the brief described the
body's shipped doze consumer as carrying **a pose**.

**They were not two readings of one fact. The contract was stale.**

### The finding

**`RestingVoice` asserts a pose.** `body/src/body/motion/voices.py:739-751` issues `bus.pull()`
on head pitch (target `REST_PITCH_TARGET` **−0.55 rad**, negative = up), head tz (**−0.028 m**,
the sink) and both antenna channels outward, **every pull scaled by `depth`**. `ForceBus.pull` is
*"I want channel `ch` at `target`"* in a weighted average (`bus.py:94-102`) — **an asserted target
position, not a suppression.**

**Suppression is a separate, second mechanism**, over a separate list
(`voices.py:588-591, 690-696`): Attention, MotionReaction, Listening, Processing, Look, Nod,
DirectedTurn, SpeechWobble. **That list excludes gaze and face-following** — so the contract's
*other* claim was correct all along and was kept. Heaviness is a third mechanism again
(`voices.py:726-731`).

So the answer to "does it park a pose or merely suppress?" is **both, by three distinct
mechanisms**, and the question was a false dichotomy. Wiring verified end to end:
`consumer.py:349` → `manager.set_resting` → the voice, constructed at `manager.py:266` with
`config.py:100`'s `rest_pitch_target = -0.55`.

**Parity is exact**: the old app parked the same pose with the same constants
(`RRRobot/robot/src/rrrobot/config.py:509-523`). Not drift.

**`gaze.hold` is not needed for sleep.** Its builders exist (`brain/src/brain/body/v2.py:536-562`)
with no live sender anywhere in `brain/src` — a builder with no sender, the familiar shape — but it
is a *different job*: pinning the head against the body's local face tracker. It stays out of
task 43's scope.

**Contract amended** at `b6798d5`; the task-31 historical quotation later in that file is left as
written, being a record of what was proposed then rather than a claim about the shell now.

### The finding underneath it: the pose exists to serve the arrival wake

`docs/rules/body-motion.md:316` records *why* the tilt is −0.55, quoting the old config:

> *"−0.55 → ~25° net up-tilt … **leaned back enough that the sunk camera still catches a person
> entering the frame**."*

and draws the conclusion itself: **"the doze pose is chosen so the camera still sees the door. A
sleeping robot that cannot see who arrives cannot be woken by an arrival."**

**The posture's entire design rationale is to enable the arrival wake — and the arrival wake is
the thing that was never lifted** (results 41: arrivals reach the brain as `trigger="presence"`,
but `_early_wake` fires only for `("voice", "web")`). **The robot today leans back to keep the
doorway in frame for a trigger nothing fires.**

That makes Part B.1 the **completion of Part A's posture**, not a separate item on a list.

### What Ryan will and will not see

**Will:** the head sink and tilt up, the antennas droop progressively over 240 s, the movement go
heavy, the idle glances and sound-seeking turns stop.
**Will not:** it stop following a face in front of it — deliberate, and the surviving half of the
contract's sentence.

### One quiet fault, logged and not fixed here

`voices.py:626`'s `RestingVoice.__init__` default is `pitch=-0.20`, **2.75× shallower** than the
live `-0.55`, and the documented reason for `-0.55` (keeping the door in frame) **does not hold at
`-0.20`**. Inert today because the manager always passes the config value — **a default that is
wrong quietly**, waiting for the first caller that omits the argument. Already flagged at
`docs/rules/body-motion.md:451`. Out of scope for task 43; named so it is not rediscovered.

---

## Part A: the watcher and the frame — landed `1292039`

### The emit rule, carried from the contract rather than invented

The brief first said "the rest frame every 20 s". **That is not what the old app did**, and the
difference is not cosmetic. `docs/contracts/body-protocol-v1.md:411-416` documents the real rule:
the 20 s watcher **ticks**, but the frame is **change-gated** — emitted when an event is pending,
when `resting` flips, or when depth moved ≥0.05 — **plus a ~60 s keepalive while `depth > 0` or
`resting`.**

**While fully awake it sends nothing at all, deliberately**, because the body's staleness rule
**fails AWAKE at 300 s**: silence already means awake. A blind 20 s push would spend 4,320 frames a
night re-asserting the state the body defaults to anyway. Correction accepted into the brief
before any code.

### Why `W` is logged on a fixed cadence, not on depth movement

Part D.2 asks for the decay curve **against tau and the night multiplier**. But `depth` is **0
until `W` falls below `rest_drowsy_at` 0.35** — roughly the **first 63 minutes** at tau 60 min
(~31 min in quiet hours). A row written only on depth movement writes **nothing through the entire
first hour of decay**, which is precisely the stretch that tests tau. So `W` is logged every 5
minutes regardless (~200 rows a night), and the curve has its beginning.

### What was built

**`brain/src/brain/body/rest_watch.py`** (new) — `RestWatcher`, period **20.0 s**.
`for_hub()` is `mute.py:135-143`'s closure in shape, honouring its stated reason rather than
merely citing it: *"a hub that raises must not leave the state half-written."* So `tick()` runs

    rest.tick(at)  ->  save the `state.rest` row  ->  take_frame  ->  push

**in that order** — a raising hub leaves a *correct* row behind, which matters because the
connect-time converge push builds its frame from that row (`body/server.py`'s
`ConvergeState.frames()`). A watcher that only *sent* would leave the row stale and the next
reconnect would push a depth from an hour ago. Four separate `except`s, each counted, so a fault
in one step cannot kill the loop. It holds `gates.rest` — **the same scalar `_decide` ticks, not a
copy**, which is the whole point.

**`row_keys.py`** — `BODY_REST_EVENT = "body.rest"`, in `BODY_EVENTS` and `__all__`. The row
carries `reason` (`cadence` | `resting` | `depth`), `w` (4dp), `depth`, `resting`, `sent`, `tau_s`,
`mode`.

**`app.py`** — built `:1632`, started on the lifespan `:1858`, torn down `:3834` (before `stop()`),
and `/health.body.rest_watch` at `:3577` carrying `period_s`, `frames_sent` and `depth`.

### The opening frame, and why it is dropped — a judgement, labelled as one

**Found by a test going red against its own implementation**, which is the best kind of red.

`RestScalar.take_frame`'s change gate has nothing to compare against until something has been sent
(`gates.py:697`, `self._sent is not None`). So **a fresh process always emits on its first tick**
— and on a brain that has just started, that frame reads `depth 0.0, resting false, event null`:
**the one frame the emit rule forbids**, and a duplicate of the state the converge push has already
sent to every connected body from the stored row. Left alone it would have opened a 20 s heartbeat
the body never asked for.

`_opening_awake` drops that frame **while still priming the gate** — `take_frame` has already
recorded `(0.0, False)` as sent — so the next real change emits normally. Anything with an event,
any depth, or `resting` goes out untouched.

**This is a decision, not a rule carried from the old app**, and it is marked as one in the code
and in the commit. It is the kind of thing that should be easy to find later if it turns out to be
wrong.

### The four tests, each seen red first

| test | the red |
|---|---|
| (a) `W` decays, twice as fast in quiet hours | `assert 1.0 == 0.36787944117144233 ± 0.01` with the watcher's `rest.tick` mutated out — i.e. **the pre-Part-A brain**; then `assert 0.3678… == 0.1353… ± 0.01` with the quiet-hours branch forced False |
| (b) depth ramps, `resting` flips with hysteresis | `AssertionError: a stir flapped 'resting': the band is not held`, by mutating the band out of `gates.py:679` |
| (c) **a frame carries the depth the scalar holds, not 0.0** | `assert 0.0 != 0.0` with the push forced to build `frames.rest(0.0, …)` |
| (d) the emit rule | `AssertionError: a fully awake watcher sent 1 frame(s); it must send none` — **red against its own implementation**, and what exposed the opening frame above |

**Two of the four reds were the builder's own errors**, corrected and re-proved rather than
explained away: (b)'s first red came from a wrong premise about stir magnitude against the
hysteresis band (`rest_stir` 0.15 is far larger than the 0.06 band, so it legitimately exits), and
(d)'s keepalive assertion wrongly assumed depth is frozen across 60 s. Both were re-proved by
mutation afterwards. **Recorded because a red obtained for the wrong reason is not evidence**, and
the distinction only survives if it is written down.

### What the orchestrator verified rather than accepted

* **`gates.py` is byte-identical to HEAD** (`git diff --quiet`) — the builder mutated it to prove
  (b) and restored it. Checked, not asserted.
* **`gate.rest` remains `MODE_SHADOW`**, `BRAIN_GATE_REST` still absent from `brain.env`.
* **(c) re-proved independently**: forcing the frame's depth to 0.0 turns it red. **Precisely: it
  failed on `"the scalar moved two thirds down the band and nothing was sent"` — a *different*
  assertion than the primary one**, because zeroing the depth made `_opening_awake` drop the frame.
  It detects the fault, which is the point, but it is not the assertion expected, and saying
  "mutation caught" without that detail would have been tidier than the truth. File restored
  byte-identical, verified by `diff`.
* **292 tests run after the restore**, by the orchestrator, not taken on the builder's word.

### Not done

**No live check against the running brain, and no restart taken.** The watcher is on disk and is
**not running**. A restart is a publish; it waits for the quiet gate and will be announced when
taken.

---

## The publish split, decided before Part B was finished

Part B's `gate.rest` change is the one piece that **alters how the robot treats Ryan**: while
resting it will not answer unless he says its name. He has consented to the behaviour. He was
still being asked **when it should start**, and that answer had not returned when the window was
being planned.

The planning session proposed **holding that one commit's publish** until his answer came back.
**That cannot work, and the reason is this project's first rule.**

> **A restart is a publish — of the DISK, not of a commit.** The units run `uv run` from the
> working tree. If the flipped default is on disk when the brain restarts, **it ships**, whether
> or not it is committed and whether or not anyone has relayed an answer.

Holding the commit would have produced **the appearance of holding the change while shipping it** —
a report that disagrees with the running system, which is the fault family this project keeps
finding, wearing yet another hat. The planning session's reply: *"My 'hold the commit' was wrong
for the reason you gave."*

### What was done instead

**The switch is a knob, not a default.**

* `GateConfig`'s rest mode **stays `MODE_SHADOW`**, with the reason and Ryan's words in a comment
  beside it. The old app shipped `rest_enabled: False`
  (`RRRobot/brain/reachyd/turn/rest.py:36`), recorded as what shipped there.
* **Activation is `BRAIN_GATE_REST=enforce`** — the env var `GateConfig` already reads, so no new
  mechanism was invented for it.
* **The publish carries everything**, gate code included, **with the gate inert.** Ryan's answer
  blocks nothing.
* Flipping it is **a config line and a seconds-long brain restart, announced as its own step.**

### What this makes untested, said plainly rather than implied

B.2's tests construct the gate in enforce mode directly, so **the name-gate logic is proven**.
**The live path is not**: the gate enforcing against a real turn, on the real robot, with the real
STT's alias list. **That is untested until the knob is flipped**, and it is recorded here as
untested rather than allowed to be inferred from "Part B passed".

### Where the authority for the change rests

Every one of Ryan's words in this task reached this session **through the planning session**, not
from his keyboard. The standing instruction is to treat those as his, and that is how they were
treated. But the record should say what it rests on: **the authority for taking `gate.rest` out of
shadow will be a relayed sentence.** That is not a doubt about the relay — it is the difference
between a fact and a fact's provenance, and only one of them survives being written down loosely.

---

## Part B: the wakes, the gate, the nap tool, the mood key — `773beed`, `850f8b4`

### B.1 — the arrival wake, and why it belongs to Part A.0

`_early_wake` fired only for `("voice", "web")`; it now fires for `("voice", "web", "presence")`
(`gates.py:1370`). Arrivals had been reaching the brain as `trigger="presence"` all along
(`mind_loop/presence.py:118`) and falling straight through.

**This is the completion of A.0's finding, not a separate item.** The doze pose tilts the head
**up** so the sunk camera still catches a person entering the frame
(`docs/rules/body-motion.md:316`). **The posture existed to serve a wake path that did not exist.**
The docstring carries the old app's ordering (`RRRobot/brain/reachyd/app.py:594-599`) so the awake
frame precedes the greeting's speech.

### B.2 — the brief was wrong, and the correction is the useful part

**The name-gate was already built.** The gate logic, the stir-and-drop, the pushed stir frame and
the `turn_null_run` row all exist and are **already tested in enforce mode**
(`gates.py:1443-1453`, drop frame `:1340-1344`, tests `test_gates.py:452,465`). Nothing needed
implementing.

What was missing was **the reason beside the default** — now `gates.py:327-344`: the old app's
`rest_enabled: False`, Ryan's *"I want feature parity"*, and that the switch is
`BRAIN_GATE_REST=enforce` **and not the default**, because the unit runs the tree. **Comment only,
no behaviour change** — which makes the separate-commit question moot.

**The wake names are not what the brief said either.** `DEFAULT_WAKE_NAMES` is
**`("Reggie", "Reachy")`** plus six seeded ASR aliases — Richie, Ritchie, Reachie, Rachine, Ricci,
Richia (`gates.py:137-156`) — not a single `reachy`. **The robot answers to two names and six known
mishearings.** Left exactly as shipped, and recorded because anyone telling Ryan "you must say
Reachy" would be telling him something narrower than the truth.

### B.3 — the nap tool needed a handshake, not a sink

**A tool that pushed `W` down directly would be undone by its own reply.** The acknowledgement
("all right, I'll nap") is a FINAL, and the terminal hook calls `wake("spoke")` — **the robot would
wake itself up saying it was going to sleep.**

So: `request_doze` / `consume_doze_intent` / `_apply_doze` (`gates.py:700,722,741`) with a TTL, and
the terminal hook honours the intent **in place of** `wake("spoke")` (`gates.py:1688`). New
`brain/src/brain/tools/rest.py`, the old note text carried verbatim; wired at `app.py:1444-1459`,
where `gates.rest` first exists.

### B.4 — worse than results 41 found: the right row with the wrong names

Results 41 found the key mismatch — `_mood_frame` reading `state.mood`, the mood loop writing
`state.mind.mood` (`mind/mood.py:56`). **It did not reach the second half: the field names were
wrong too.** The consumer wanted `at` and `dominant`; the writer emits `updated_at` and
`suggested_emotion`, with intensity off the episode.

**Fixing the key alone would have built the frame out of three missing fields** — the right row
with the wrong names, the same fault one level down, and **it would have looked fixed**. The second
red proves it: against the key-only fix, `assert None == 'curious'` — **frame present, content
empty.**

`MOOD_STATE_KEY = "mind.mood"` (`row_keys.py:248`) is now the single source for both
`server.py:265` and `self_block.MOOD_KEY` (`:88`), so they cannot drift apart again. And
`build_mood` gains **its first caller** (`server.py:289`) — it had none anywhere in `brain/src`.

### The reds, each seen before its green

| test | the red |
|---|---|
| arrival wakes the resting robot | `assert 0.139… == 1.0` |
| arrival wakes the body **before** the greeting speaks | `assert 4 < 2` — frames were `[ack, user_message, delta, delta, rest, run_state]`: **the only wake was the late one** |
| the stir-drop writes its ledger row with the reason | `assert 'no wake name' in ''` |
| the nap tool (8 tests) | `assert 1.0 < 0.15` |
| the converge mood frame | `assert ['mute','beeps'] == ['mood','mute','beeps']`, then `assert None == 'curious'` |

### What the orchestrator verified rather than accepted

The builder edited the **live gate file**, so:

* **`rest_mode` is still `MODE_SHADOW`** — at the dataclass (`gates.py:345`) **and** in `from_env`
  (`:385`). Both read directly.
* the stir reason string is back at `:1449`; `git diff` showed only intended hunks.
* **B.1 re-proved by an independent mutation**: removing `presence` from the trigger tuple turns
  both arrival tests red — one with *"the arrival produced no awake frame at all"* — and
  `gates.py` was restored **byte-identical**, checked with `diff`.
* every affected test run by the orchestrator, exit 0.

### Untested, stated rather than implied

* **The live rest gate.** Every rest-gate test forces `rest_mode=MODE_ENFORCE` in its own fixture.
  **The shipped default is shadow, so on the real robot the name-gate still only logs.** Untested
  until `BRAIN_GATE_REST=enforce` is set and the brain restarted.
* **The arrival wake on a real arrival** — presence turns come from perception; only the synthetic
  path is exercised.
* **The `rest` tool being chosen by the model.** The executor and the handshake are tested; the
  tool-loop call is not.

---

## Part D, step one: the publish, and the robot asleep within five seconds

**Brain restarted 2026-09-18T07:30:17Z**, on the quiet gate's **direct** read taken in the same
call — runs whose newest row is `PENDING`/`STREAMING`, joined on `MAX(id)` per `run_id`: **0**.
Brain `active`, `health 200` five seconds later.

### The first tick already carried a real depth — the one-hour prediction was moot

    running true · period_s 20.0 · frames_sent 1 · depth 1.0 · resting true
    w 0.1363 · ticks 1 · errors 0

**Not `depth 0.0`.** The brief expected ~an hour of waiting because `W` starts at 1.0. But **the
decay is computed from elapsed time, not accumulated by ticking**: Ryan's last turn was
**06:30:30Z**, the restart **07:30:17Z**, one hour, and in quiet hours tau is halved to 1800 s, so
`exp(-3600/1800) = 0.135` against the measured **0.1363**. The arithmetic lands. **The answer was
there in five seconds.**

### The ordering was vindicated within five seconds, by a case nobody wrote it for

That first frame reached **`clients_last: 0` — nobody.** The watcher ticked before the body
finished reconnecting (~2 s after a brain restart).

**The robot slept anyway, because the ROW carried it.** The connect-time converge push builds its
frame from `state.rest`, and the watcher writes the row **before** it pushes. Confirmed from the
body's own side:

    eyes.rest          {"depth": 1.0, "resting": true, "surfaced": false}
    eyes.counts.rest   10
    motion.glances.resting   true
    audio_detail.rest  [1.0, true, null, ""]        (event null = the converge push)

**Had the watcher only sent, the frame would have gone to zero clients, the row would have held a
stale depth, and the body would have converged AWAKE while the brain believed it was asleep** —
the exact divergence this project keeps finding. The ordering came from `mute.py`'s reason
(*"a hub that raises must not leave the state half-written"*), written for a raising hub, and it
caught a reconnect race instead.

### The emit rule, confirmed live

    07:31:42Z  frames_sent 2  clients_last 2  w 0.1303  ticks 5
    07:32:07Z  frames_sent 2  clients_last 2  w 0.1289  ticks 6
    07:32:32Z  frames_sent 3  clients_last 2  w 0.1275  ticks 7
    07:32:57Z  frames_sent 3  clients_last 2  w 0.1261  ticks 8

**8 ticks, 3 frames** — one per ~60 s, the keepalive, exactly as specified; the change-gate holds
between them because depth is pinned at 1.0 and `resting` has not flipped. **`clients_last: 2`**
(the body and the console) is the *live push path* proven, where the first frame had proven only
the row. **Both halves of the watcher are now confirmed against the real robot.**

### A measurement that aliased, and the non-bug it nearly produced

Those four samples give an apparent decay constant of **~2290 s (38 min)** — matching **neither**
the configured 3600 s nor the night-halved 1800 s. The naive conclusion is *"the night multiplier
is not working"*.

**It is working.** The `body.rest` row says so directly:

    {"event":"body.rest","reason":"depth","w":0.1363,"depth":1.0,"resting":true,
     "sent":true,"tau_s":1800.0,"mode":"shadow"}

**The apparent rate is a sampling artefact.** `/health` reports a `w` that only advances on the
**20 s tick**, and the samples were taken every **25 s**. Each sample reads a value up to 20 s
stale, so 25 s of wall clock reports 20 s of decay, inflating apparent tau by exactly **25/20**:
`1800 × 1.25 = 2250 s` against ~2290 measured, the remainder being rounding at four decimals.

**Recorded because the wrong version of this is a bug report.** A reading taken at face value would
have sent someone to hunt a working multiplier — *the instrument's own update period aliased the
quantity it reports*, which is a member of the same family as a check that measures nothing, and
the only defence is knowing the sampling rate of the thing you are reading.

**For Part D's night**: read `W` from the **`body.rest` ledger rows** (written on the watcher's own
tick, 300 s cadence), **never** by polling `/health` on an interval that is not a multiple of 20 s.

`"mode": "shadow"` in the row also confirms, from the running system, that **the name-gate is not
enforcing** — as intended until Ryan's timing answer.

---

## Part D, step two: the two flags deployed — and what the second one revealed

**Engine restarted 2026-09-18T07:32:20Z** on the gate's direct read (busy runs **0**), **serving
07:43:49Z** — **11 min 29 s of no brain**, inside the ~12 announced. The robot **stayed asleep
throughout**: the rest state lives in the brain and the body, not the engine, so what it lost was
the ability to answer, not the ability to doze (`eyes.rest {"depth": 1.0, "resting": true}` before
and after).

### The launch line, and why the flags went where they did

    HF_CACHE=/var/tmp/hf-qwen28 MODE=hybrid CTX=131072 YARN=0 MTP=0 SEQS=8 GPU_MEM=0.70 \
    PREFIX_CACHE=1 DET_TOPK=1 EXACT_TOPK=0 PAD_M4=0 DRAFT_VOCAB=1 MADVISE=random \
    EXTRA="--scheduling-policy priority --enable-prompt-tokens-details" \
      ./scripts/serve.sh

`~/Repos/qwen3.8-Flash-DGX` is a **read-only upstream clone**. Editing `serve.sh` to add the flags
would have broken that rule *and* put our change where an upstream pull clobbers it. **`EXTRA` is
the seam the script already provides** (`serve.sh:64`), so the line stays reproducible and nothing
upstream was touched.

**Verified in the RUNNING container's argv**, not in the command that was typed — because what was
typed is not evidence of what is deployed:

    argv[26] --scheduling-policy    argv[27] priority    argv[28] --enable-prompt-tokens-details

Confirmed after: engine 200 · brain 200 · robot 200 · shell link reattached
(`brain_id hexapod-a0f61bf09f7d`, connected).

### The second flag works — and the number it exposes is zero

`usage.prompt_tokens_details` **now appears**, where the gateway had never once seen it:

    {"cached_tokens": 0, "created_cache_tokens": 0, "multimodal_tokens": null}

**But `cached_tokens` is 0 on every call, including identical repeats.** That is not an accounting
gap. Three instruments agree:

| read | result |
|---|---|
| `cached_tokens` over 3 identical 578-token prompts | **0, 0, 0** |
| `vllm:prefix_cache_queries_total` → `hits_total` | **5,411 queries, 0.0 hits** |
| **TTFT**, cold unique vs 3 repeats of one ~730-token prompt | **0.493 / 0.443 / 0.453 / 0.429 s — flat** |

**The latency read is the one that settles it.** A counter can be a metric that measures nothing;
**time cannot lie about a prefill that was skipped.** If the cache were hitting, the second and
third identical prompts would skip ~700 tokens of prefill and TTFT would fall visibly. **It does
not move.** So the counter is truthful and the cache genuinely never hits.

Prefix caching is not misconfigured: `--enable-prefix-caching` is in argv, and the engine logs
*"Mamba cache mode is set to 'align' for Qwen4ExpForConditionalGeneration by default when prefix
caching is enabled"* — enabled, acknowledged, no warning.

**Cause: unproven.** The leading candidate is the architecture — this is a hybrid model whose
linear-attention/GDN layers carry recurrent state that a block-level prefix cache cannot restore,
so a "hit" is never admissible. **Stated as a candidate, not a conclusion.**

### Why this matters beyond one zero

**The brain aligns an 800-token prefix (`BRAIN_PREFIX_BLOCK=800`) to earn prefix-cache hits, and
results 28 and 41 both reason about "the brain's warm prefix in the engine's prefix cache".** If
the cache never hits on this model, **that alignment is buying nothing**, and every statement built
on a warm prefix needs re-reading. This was invisible until tonight because **the field that would
have shown it did not exist** — the flag was missing, so the quantity was unobservable, and an
unobservable quantity gets assumed.

**That is the flag's real yield**: not a number we wanted, but a number we were wrong about,
made visible. Carried to the next-slice list as its own question.

### What step two does NOT establish

**`--scheduling-policy priority` is deployed and unmeasured.** It is in argv; **priorities taking
effect is a different claim**, and nothing has created the contention that would show it. Task 42's
yield rule depends on it and stays **untested**. The flag's presence is not its proof.

---

## CORRECTION, 07:50Z: the section above is WRONG. The prefix cache works.

**Everything in "the second flag works — and the number it exposes is zero" is wrong except the
observations. The conclusion drawn from them was mine and it was false.** It is left standing above,
not deleted, because a retraction that erases what it retracts teaches nothing.

### The decisive read

A shared prefix of **~4,785 tokens**, three calls:

    before   queries=5,411   hits=0.0
    call 1   TTFT 2.704 s    (cold)
    call 2   TTFT 0.429 s    <- 84 % drop
    call 3   TTFT 0.421 s
    after    queries=16,694  hits=6,400

and non-streaming, the flag's own field:

    prompt=3755  cached_tokens=3200  (85 %)     3200 = 4 x 800 exactly

**The prefix cache hits, `cached_tokens` fills, and results 28's 93.6 % stands.**

### What I actually did wrong

**`/metrics` reports `block_size` 4. The true block size is 800** — results 28:1512 already records
this, in a table of *"instruments that assert something false while the behaviour underneath is
fine"*. **Prefix caching registers at block granularity**, so a prompt must share a **full 800-token
block** before a single hit is possible.

**My test prompts were 578 and ~730 tokens. Below one block.** Zero hits was the correct and
inevitable answer **to the question I accidentally asked**, which was not the question I thought I
was asking. `3200 = 4 × 800` in the read above confirms the 800 directly.

### The trap, which is the part worth keeping

I wrote: *"It is not an accounting gap. Three instruments agree."* — `cached_tokens`, the engine
counters, and TTFT.

**All three agreed because all three were fed the same too-short prompt.** They were not three
independent confirmations; they were **one flawed input observed three ways**. The TTFT read, which
I singled out as the one that "cannot lie about a prefill that was skipped", was true and
irrelevant: no prefill *could* be skipped when nothing cacheable had been offered.

> **Agreement among instruments that share a common input is not corroboration.** Independence has
> to be in the *input*, not in the readout. Three readings of one mistake agree perfectly.

That is a sharper form of the rule this project already had, and it cost a published conclusion
that reached into two other results files to learn.

### What was right, and what results 28 already knew

* **Results 28 was right**: 93.6 % hit rate, and `cached_tokens` asserting 0 **because the flag was
  absent** — which is exactly why it is listed there as a false instrument.
* **The flag works**, and is now doing its job: `cached_tokens` 3200 of 3755.
* **The "Mamba cache mode align" line is not new** — it is in the archived 2026-09-11 boot log, the
  same instance results 28 measured. The architecture hypothesis was dead before the test.
* **The brain's 800-token alignment (`BRAIN_PREFIX_BLOCK=800`) is correct and is buying exactly
  what it was designed to buy.** My claim that it "buys nothing" was false.

**Nothing in results 28, results 41 or the design summary needs re-reading on my account.** The
reconciliation the planning session asked for is answered: **both records were right, and the new
one was mismeasured.**

---

## Part D.2's instrument, and tau verified to sub-percent

`bench/43/gx10-1/night_read.py` — reads the night from the **`body.rest` ledger rows**, never by
polling. Its header carries the reason, so the next person cannot repeat the mistake:

> the field advances only on the 20 s tick, so a poll on any interval that is not a multiple of
> 20 s reads a value up to 20 s stale and inflates apparent tau by (poll / 20). On 2026-09-18 a
> 25 s poll gave 2290 s against a true 1800 s and **nearly became a bug report against a working
> night multiplier**.

### The cadence rows do exactly what they were added for

    ts                         reason         w  depth  rest   tau_s
    2026-09-18T07:30:18.341Z   depth     0.1363   1.00  True    1800
    2026-09-18T07:35:18.441Z   cadence   0.1153   1.00  True    1800
    2026-09-18T07:40:19.722Z   cadence   0.0976   1.00  True    1800
    2026-09-18T07:45:19.748Z   cadence   0.0826   1.00  True    1800
    2026-09-18T07:50:19.761Z   cadence   0.0699   1.00  True    1800

**Measured tau per consecutive pair, against the tau each row carries:**

    07:30 -> 07:35   300 s   tau 1794   row 1800   ratio 0.996
    07:35 -> 07:40   301 s   tau 1808   row 1800   ratio 1.004
    07:40 -> 07:45   300 s   tau 1798   row 1800   ratio 0.999
    07:45 -> 07:50   300 s   tau 1797   row 1800   ratio 0.998

**The night multiplier is verified to better than 0.5 %.** `REST_TAU_S` 3600 halved by
`REST_NIGHT_MULT` 2.0 during quiet hours (23→08, wrap-aware, `gates.py:181`) gives 1800, and the
robot's own decay matches it four times over.

**This is the measurement the brief's original row rule could not have produced.** Depth is pinned
at 1.0 the whole time — a row written only when depth moves would have written **one** row, and the
curve would not exist. The fixed 300 s cadence was added for exactly this and earned itself within
twenty minutes.

**It is also the aliasing-free version of the reading that fooled me.** Same quantity, same
minutes, same robot: polled at 25 s it said 2290 s; read from the rows it says 1794–1808. **The
instrument was never wrong — the sampling was.**

`"mode": "shadow"` on every row confirms from the running system that the name-gate is not
enforcing, as intended until Ryan's timing answer.

### The quiet-hours boundary, observed at the second

**08:00Z came and `tau_s` doubled, live, in the robot's own rows:**

    2026-09-18T07:55:19.815Z   cadence   w 0.0592   tau_s 1800
    2026-09-18T08:00:19.839Z   cadence   w 0.0504   tau_s 3600      <- quiet hours ended

**The wrap-aware 23→08 window (`gates.py:181`) is confirmed against the wall clock**, not against
the config that declares it. Six decay pairs, five of them clean at 1794–1808 s against 1800.

**And the sixth pair — the one the instrument flagged as a fault — is the strongest evidence in
the set.** `07:55:19 → 08:00:19` measured tau **1864 s** against the **3600** its row carries:
ratio **0.518**, which the script called `<-- OFF`.

**It is not off. That window straddles the boundary**, so it decayed for 281 s at tau 1800 and
19 s at tau 3600, while the row reports the tau in force at its *end*. Predicted against measured:

    predicted w-ratio  0.85096     measured 0.85135
    predicted tau      1859 s      measured 1864 s      agreement 99.72 %

**A 99.7 % match on a window whose two halves ran at different rates.** The apparent anomaly is the
multiplier *changing*, caught in the only five-minute window where it could be caught, and the
arithmetic of the crossing reproduces to three figures.

**`night_read.py` was taught the difference** rather than having its threshold widened: a window
whose two rows carry **different** `tau_s` is labelled `BOUNDARY (expected)` and not counted as a
fault; a window with the *same* tau either side that misses by >10 % is still `OFF`. **Widening the
band would have hidden a real fault to silence a correct reading** — the distinction is in *why*
the pair differs, not in how far.

### What the night has established so far

* **The watcher runs, ticks, writes and sends** — 7 rows, 0 errors, no gaps.
* **tau is right to better than 0.5 %**, and **the night multiplier is right at the second.**
* **The robot has been asleep since 07:30:22Z**, depth pinned at 1.0.
* **`mode: shadow` on every row** — the name-gate is not enforcing, from the running system.
* **Still untested**: every wake path. Nothing has woken it — no arrival, no voice, no name, no
  nap tool. **Part D's real question is not whether it sleeps but whether it wakes**, and that
  needs Ryan.

### A clock error of mine, corrected

I wrote that it was "09:33 his time" and that Ryan's arrival was imminent. **It is ~01:33 his time
— he is Pacific.** I derived his local time from **the Pi's** timezone (BST), which is the robot's
offset and not his.

**This is the clock rule applied to the wrong host.** CLAUDE.md's rule says *a timestamp from
another host carries that host and its offset or is converted*; I converted correctly and then
attached the result to a **person** rather than to the machine it belonged to. The Pi being in BST
says nothing about where Ryan is sitting.

**It matters for the night, not just for tidiness**: his last turn at 06:30:30Z was **23:30 his
time**, which is a person going to bed, and his arrival is **hours** away, not minutes. So the
night is a genuine night, the robot's hour of sleep is the beginning and not the end of it, and
nothing should be scheduled on the expectation of an imminent wake.

### Design note: `W` has no floor, and what that does to the night's readings

`RestScalar.tick` is `self.w = max(0.0, min(1.0, self.w * exp(-dt / tau_s())))` (`gates.py:666`)
— **clamped to [0, 1] with no positive floor.** So `W` halves toward zero indefinitely: 0.1363 at
07:30, 0.0074 at 09:55, **0.0027 at 10:55**, and by morning it will be around 1e-4.

**Nothing breaks, and nothing should change.** `depth` is clamped at 1.0 and `resting` is a
hysteresis latch, so **the robot's behaviour saturated at about two hours and has been constant
since.** The note is about the *readings*, not the code:

**Past ~2 h asleep, depth stops being observable.** Every row from then to morning says
`depth 1.00`, so the night's remaining information content is **the first wake and nothing else**.
The decay curve was fully characterised by 10:00 — both taus, the boundary crossing, four
significant figures — and the hours after that confirm a state that cannot change until someone
moves. **Worth knowing in advance rather than discovering at the morning read.**

### The emergent consequence: the deeper it sleeps, the less a stir does

This falls out of the arithmetic and **was not designed**. A stir adds `REST_STIR` 0.15
(`gates.py:165`); `resting` exits only at `rest_at + HYST_BAND` = 0.15 + 0.06 = **0.21**
(`:164, :169`). So:

    w 0.14   (just dropped off)     stir -> 0.29     WAKES, exits resting
    w 0.05   (an hour asleep)       stir -> 0.20     stays asleep
    w 0.0027 (tonight, 3.5 h)       stir -> 0.1527   stays asleep

**An overheard, un-named utterance can rouse a robot that has just nodded off, and cannot rouse
one that has been under for an hour** — and by the small hours it takes a full `wake()` to 1.0,
which only a name, a turn or an arrival provides. That is a rather lifelike property, and it
emerges from two constants that were carried from the old app for unrelated reasons.

**It is currently unreachable**: the stir path lives behind `gate.rest`, which is `shadow` on every
row of this night. **It becomes live only when Ryan's timing answer turns the gate on**, and it is
worth telling him — *"it gets harder to disturb the longer it has been asleep"* is a sentence about
his robot, not about a constant.

---

## Part D: THE ROBOT WOKE, AND THE INSTRUMENT BUILT TO RECORD IT DID NOT

**The night's headline is a defect in the code this task shipped.**

Ryan returned at ~15:16Z. The robot woke: `w` went from `0.0` to **0.9971**, `depth` 1.00 → **0.00**,
`resting` 1 → **0**. **And no wake row was written.** The only non-`cadence` row in the entire
night is still the very first one, at 07:30:18.

    15:15:23.240Z   cadence   w 0.0      depth 1.00   resting 1
    15:20:23.267Z   cadence   w 0.9971   depth 0.00   resting 0     <- a CADENCE row caught it

The wake was recorded only because a five-minute cadence row happened to land afterwards. **Part
A.2's rule — "written on every change of `resting`" — did not fire**, and Part D's central
measurement (*"when `resting` flipped, the first wake of the morning and what caused it"*) has **no
row naming a cause.**

### The defect, exactly

`rest_watch.py:191` reads `was_resting` **immediately before** calling `self.rest.tick(at)`, and
`:209` computes `flipped = self.last_resting != was_resting`.

**So `flipped` is true only when the watcher's OWN tick changes `resting`.** But a wake happens in
the **turn path** — `GateStack._decide` calls `rest.wake()` — **between** watcher ticks. By the
next tick the scalar is already awake, `was_resting` reads `False` too, and **the flip is
invisible.**

**The watcher can only detect flips it causes itself, and it never causes a wake.** It compares
before-and-after *its own call* instead of against the last state it recorded.

**And the field that would fix it already exists and is dead.** `self._row_resting` is initialised
(`:137`), assigned on every row (`:270`), and **never read anywhere** — a writer with no reader,
sitting one line away from the bug. The fix is to compare `self.last_resting` against
`self._row_resting` rather than against a value read microseconds earlier in the same tick.

### Why the tests did not catch it

Every rest-watcher test drives the scalar **through the watcher**. None drives a flip from
**outside** it — which is how every real wake happens. **The test suite exercised the only path
that cannot produce the bug.**

That is the same error as this morning's prefix-cache conclusion, one level up: **an input built
so that the failure could not appear.** There, three instruments agreed because all three were fed
a too-short prompt; here, four tests passed because all four moved the scalar the one way the
watcher can see. **Agreement across tests that share a common harness is not coverage.**

### What it cost, and what it did not

**It cost Part D its primary evidence.** The wake happened, the robot came back, the behaviour was
correct — and the record of *what caused it* does not exist. The morning read can say the robot
woke between 15:15:23Z and 15:20:23Z and **cannot say why** from the rows this task built to say so.

**It cost nothing behaviourally.** The frame path is separate and unaffected: the body received the
wake and came up. **This is an observability defect, not a functional one** — which is precisely
why it survived a night of green health fields.

**Not fixed in this session.** Ryan is mid-conversation and a brain restart would cut him off; the
one-line fix and its test — a flip driven from outside the watcher, seen to fail against
`:191/:209` — ride the next publish at the quiet gate.

### A reading note for the morning, recorded before anyone trips on it

`w` displays **`0.0`** in rows from ~14:00Z. **That is four-decimal rounding, not a floor.** The
predicted value at 14:55 was **3.679e-05**; `exp` never reaches zero and `tick` clamps only at
`max(0.0, …)`. No behavioural consequence — `wake()` sets `w = 1.0` outright — but a reader seeing
`w 0.0` could reasonably conclude the scalar had bottomed out or died.
