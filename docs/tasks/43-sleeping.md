# Task 43: sleeping, lifted whole (the brain's half of a body that already dozes)

**Box:** gx10-1 (the brain). No shell change except a touch poller, which
rides the next shell wheel and is named here so the two land together.
**Depends on:** results 41 closed. **Results:** `docs/results/43-sleeping.md`,
raw under `bench/43/gx10-1/`. Written
2026-09-18 05:06Z on Ryan's word of
2026-09-18: "I want feature parity."

## Goal

Results 41's read (2026-09-18) found sleeping half-built: the body's full
doze consumer shipped in task 38 and works (the rest voice with its pose,
the depth-scaled suppression of the attending voices, nod-off cycles in
the 0.55 to 0.95 band, the 240 s antenna surrender, staleness failing
awake at 300 s, the eyes fading with depth and off while resting), but
the brain has no loop to drive it: the old app's 20 s rest watcher was
never lifted, `RestScalar.tick` advances only inside a turn, and every
surviving frame-taking site is preceded by a `wake()`, so `depth 0.0` is
the only rest frame the brain can emit. The arrival wake was not lifted,
`gate.rest` is in shadow, and there is no `body.rest` ledger row. This
task lifts the old app's sleeping whole, as `docs/rules/brain-core.md`
section 6 and sections 3 to 5 carry it, with the old values, and
measures it on the robot over one night.

## The rules, from `docs/rules/brain-core.md` section 6 (values carried)

- Wakefulness `W` in [0, 1], `W *= exp(-dt / tau)` per tick, snapping to
  1.0 on interaction; tau 60 min (floor 60 s), divided by
  `rest_night_mult` 2.0 during quiet hours 23:00 to 08:00 (wrap-aware).
- Depth `clamp((drowsy - W) / (drowsy - rest_at), 0, 1)` with
  `rest_drowsy_at` 0.35 and `rest_rest_at` 0.15; `resting` flips at
  `W < rest_at` and exits at `W >= rest_at + 0.06` (hysteresis so a stir
  cannot flap it).
- Reset tiers: EARLY (an admitted voice or web turn wakes before
  speech), LATE (a FINAL wakes with "spoke"), STIR (+0.15 on overheard
  non-name speech while resting, a rest-gate drop).
- The rest name-gate (section 3): not resting, pass; resting and the
  name heard, `wake`; resting otherwise, `stir` and drop, with a stir
  frame pushed so the body eases up and the eyes ember. Wake names from
  `REST_NAMES`, default `reachy`, word-boundary and case-insensitive with
  the STT's alias list refreshed, exact match not fuzzy.
- Surface and settle: a deliberative wake while resting half-rouses;
  a non-FINAL terminal settles; `W` untouched by either.
- The old app's watcher: a 20 s task calling `rest.tick()` then
  broadcasting the rest frame (`RRRobot/brain/reachyd/main.py:121-137`).
- The arrival wake: a person appearing calls `rest.wake("presence")` and
  broadcasts so the awake frame precedes the greeting's speech
  (`RRRobot/brain/reachyd/app.py:594-599`).
- The nap tool: the old app's `rest` tool ("go take a nap") sends `W`
  down; lifted as a tool in the registry with its old name and effect.

## Part A: the watcher and the frame

1. A 20 s rest watcher in the brain's app: `tick()` every 20 s, and the
   rest frame (contract v2 4.8, "unchanged from v1 4.9 plus ts", six
   fields: type, depth, resting, event, reason, ts) emitted as the v1
   contract's own rule states it (body-protocol-v1.md:411-416):
   change-gated, when an event is pending, when `resting` flips, or
   when depth moved 0.05 or more, plus a keepalive about every 60 s,
   and only while depth is above 0 or resting; while fully awake the
   old app sent nothing, deliberately, because the body's staleness
   rule fails awake at 300 s and silence already means awake
   (corrected 2026-09-18 05:09Z; the brief's "the five fields" and an
   unconditional 20 s push were wrong). Before the code, reconcile v2
   4.8's statement that the rest frame "parks no pose" and does not
   suppress face-following with this brief's description of the
   shell's rest voice as carrying a pose; record which is
   authoritative, since task 31 spent a session on exactly that. The
   watcher's period, the frame count and the last depth on `/health`.
   This task's publish restart carries the two verified engine flags
   (results 28's dated addendum, cec0483) so task 42's Part B inherits
   a working priority scheduler: one restart, both purposes.
2. A `body.rest` ledger row type in `row_keys`, written on every change
   of `resting` and on every frame whose depth moved by 0.05 or more,
   and `W` itself logged on a fixed cadence of five minutes (about 200
   rows a night), because depth stays 0 for the first hour of decay at
   tau 60 min and a row rule keyed on depth would record nothing of
   the part of the curve that tests tau and the night multiplier
   (corrected 2026-09-18 05:09Z); the counts with their queries.
3. `gate.rest` out of shadow, by Ryan's word: asked on 2026-09-18
   whether he wants the speech gating while asleep, where at midnight
   the robot will not answer unless he says its name, he said "I want
   feature parity"; the knob's default changed with that reason, and
   the old app's `rest_enabled False` recorded as what shipped there,
   so parity is with what the old app could do and with his memory of
   it sleeping, the knob file that would settle it not existing on
   this box (stated 2026-09-18 05:09Z).
4. Tests seen to fail: `W` decays with no interaction and halves faster
   in quiet hours; depth ramps between 0.35 and 0.15 and `resting`
   flips with hysteresis; a frame carries the depth the scalar holds
   rather than 0.0 (the fault this task exists for, asserted).

## Part B: the wakes and the gate

1. The arrival wake: `trigger="presence"` reaches `_early_wake` and
   broadcasts before the greeting's speech; a test that an arrival while
   resting produces an awake frame before the first spoken clause.
2. The rest name-gate live: while resting, a voice turn without the
   name earns a stir and no reply; with the name, a full wake and the
   turn proceeds; the stir frame pushed. Tests for both, seen to fail,
   and the ledger row for a stir-drop carrying the reason.
3. The nap tool lifted with its old name, its effect on `W`, and the
   spoken acknowledgement the old app gave; a test that it takes `W`
   below `rest_at` and the next frame reads `resting true`.
4. The converge mood frame: `ConvergeState._mood_frame` reads
   `state.mood` where the mood loop writes `state.mind.mood`; one key,
   one constant, a test seen to fail; and `build_mood` gains its caller
   on the same converge path (results 41 found both).

## Part C: the touch poller (the next shell wheel's item, named here)

The old app's `TouchSensor` (`RRRobot/robot/src/rrrobot/main.py:987-1012`)
toggled mute on touch and is not a wake path; the shell has no poller
and `body.touch` has never been written. The wheel adds the poller with
the old debounce and sends the touch frame (contract 4.x, already built
on the brain's side); the brain's mute toggle on touch as the old app
had it. Recorded in this task's results as the shell's half with the
wheel that carries it.

## Part D: the night

1. Publish at the quiet gate, announced; then one night with the robot
   unmuted if Ryan agrees (the mute stops the name from waking it), or
   muted with the arrival wake as the only tested wake.
2. Read the next morning: `W` and depth over the night from the
   `body.rest` rows (the decay curve against tau and the night
   multiplier), when `resting` flipped, the body's own report (the eyes
   off, the antenna surrender, nod-off cycles from the shell's journal),
   the first wake of the morning and what caused it (arrival, name, or
   a turn), and whether any turn was answered while resting without the
   name (a failure of the gate).
3. Ryan's one observation, asked once: did it look asleep, and did it
   wake the way he expected.

## Out of scope

Any change to the body's doze consumer (it works); the SEV detector
(task 42); the emotes' tuning; the mood loop beyond the key fix.

## Rules

CLAUDE.md's, all. A restart is a publish at the quiet gate, announced;
every count with its query; every check seen to fail; a rule that
cannot be exercised before the night is recorded untested; one line to
the planning session per push meant for Ryan.
