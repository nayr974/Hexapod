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

## Part A: the watcher and the frame

*(in progress)*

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
