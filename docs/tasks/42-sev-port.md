# Task 42: the SEV detector, ported: motion-triggered clips to the VLM, with novelty and salience

**Box:** gx10-1 (perception owns the camera; the VLM is Tier A or Tier B
as section 6.3 gives the gist). **Depends on:** results 41 closed; task
43 may run beside it (brain-side, separate files). **Results:**
`docs/results/42-sev-port.md`, raw under `bench/42/gx10-1/`. Written
2026-09-18 05:05Z on Ryan's word of 2026-09-18: "I just wanted to ensure
it's in the plan, since it seemed missing", and "I want feature parity".

## Goal

The old app's SEV detector watched an ego-compensated motion signal,
kept a passive frame buffer, and on a sufficient trigger sent a short
clip to the VLM as one video, so the model took its temporal path rather
than seeing a pile of stills; each record carried what is going on, what
just changed, a composed salience and a novelty score, with keyframes,
confirmation and a refractory period. Ryan's examples of what it
produced: "a man sat down at a desk", "a man drinks from a cup", "a man
is lifting weights", with a novelty assessment. The plan absorbed it into
perception (section 3) and never gave it a slice; `docs/rules/sev-
detector.md` (2026-09-17, sixteen sections) carries its rules and
constants with sources, and its section 15 lists what this brief must
decide. This task ports it as a rule, not as code: the detector runs in
the perception unit against the frames it already pulls, its events
reach the model's room block and the activity-novelty consumer, and the
first night of events is read.

## The rules carried (from `docs/rules/sev-detector.md`, values as marked)

- **A sequence, always** (section 2): a clip of fewer than two frames is
  dropped before describe; every frame goes in one request; the model
  needs a container, not a frame list, to take its temporal path (an
  engine fact, re-verified here against Tier A).
- **Clip geometry** (section 2, re-derive): live was 16 frames 0.25 s
  apart at long edge 1280 and JPEG 65; the code default 6 at 0.4 s;
  measured-best for a replaced model 8 to 10 at 0.5 s. Ryan (2026-09-18):
  Qwen3.8-Flash-Next samples video at 2 fps whatever the input rate.
  Part A.1 reads the model's video processor config for its sampling
  rate first; the clip is built at that rate, and frames above it are
  never sent.
- **The trigger** (section 8, carry the rule): residual motion after
  ego-compensation, `cv2.phaseCorrelate` per frame pair with the second
  frame warped and a margin cropped, Sobel-gradient difference over
  160x90 grays; `motion_fire` at `sev_motion_thresh` 8.0 or `low_fire`
  every 25 s regardless; a clip dropped when the confident global shift
  exceeds `sev_egomotion_px` (25 default, 50 live because 25 dropped
  every head-tracking clip); scored twice, on the window for the gate
  and on the assembled clip for the record.
- **The output** (section 6, re-decide the transport): one record per
  surviving event with ts, text, kind, salience, novelty, novelty
  prior, motion, metric, vl_score, trigger, emitted, confirmed,
  confirm_via, keyframe; plus the sustained "current doing" state
  rewritten every cycle. Section 15.7's missing fields added: an id, an
  actor with confidence, and an interval (onset and end).
- **Novelty** (section 9): `1 - max over the ring of similarity(text,
  prior) x 0.5^((now - prior.ts) / decay)`, embedding cosine with a
  lexical fallback; an empty ring is novelty 1.0 (the opposite of the
  activity-novelty gate's "blind is not novel", flagged).
- **Salience** (section 10, re-run the method not the number): `0.25
  novelty + 0.15 min(motion/100, 1) + 0.60 vl_score`, emit at 0.3; the
  model's own score earned 0.6 by measurement and the method (drop the
  term, count flipped emits, check the distribution) is re-run here
  before the weights are trusted.
- **Keyframes** (section 12): the mid frame of an emitted event, time-
  sized retention 1800 s, housekeeping never breaks the emit path.
- **Confirmation** (section 11) and the **refractory** period as the
  rules carry them.

## Part A: the reads before any code

1. The model's video input: the processor config's sampling rate and
   frame limits for Qwen3.8-Flash-Next as served (Tier A) and for the
   Tier B VLM the gist uses, read from the served models' configs; how
   a video is presented to each engine's chat API (a container, a frame
   list, or both), verified with one bench request per engine on a
   bench session, never the live one; the cost of one 16-frame clip in
   prompt tokens and in time on each, with the command, and its effect
   on a concurrent turn's TTFT on Tier A, since task 41 measured
   perception and the engine competing for the GPU with zero overlap
   between states and routing clips to Tier A puts that load on the
   engine for the first time (added 2026-09-18 05:09Z); the Tier B bench requests
   cost real money per clip, expected and counted.
2. The frame source: perception pulls JPEGs at 14 Hz (results 40 A);
   whether a rolling window of the last N seconds of frames exists in
   the perception process (section 15.4 says the old design never grew
   one) and what owning one costs in memory at the pull's resolution;
   where the ego-compensation's inputs come from (the head pose the
   gaze relay already carries).
3. The decision of section 15.1, one activity-novelty organ or two,
   made with the read of what `mind-faculties.md` section 23's
   consumer needs, and written before the code.

## Part B: the detector in perception

1. A rolling frame buffer sized by the clip geometry decided in A plus
   the pre-roll of section 15.3 (built, never ran in the old app); the
   motion signal and the ego-compensation as carried; the trigger.
2. The clip assembled at the model's sampling rate and sent to the
   VLM chosen in A, through the model gateway with `tier` and
   `priority` set so it yields to speech (the gist's rule, results 33);
   the reply parsed as section 15.6 decides, surviving a prose reply.
   Dependency (2026-09-18 05:09Z): the live engine runs the default fcfs scheduler
   and ignores priority until `--scheduling-policy priority` is on its
   launch line; task 43's publish restart carries that flag and
   `--enable-prompt-tokens-details`, so this part starts after that
   restart and reads the scheduler's policy from the running argv
   before trusting any yield number.
3. The record with its fields, written to the store as an event row
   type (`perception.event` or as `row_keys` decides), the keyframe
   kept, the sustained state on the room row.
4. Novelty and salience as carried, with the salience method re-run on
   the first fifty real clips before the weights are fixed.
5. The silent-detector rule (section 15.9): health carries the describe
   rate and the emit rate separately, and a describe rate of zero for
   longer than three trigger intervals is a fault on health, since a
   producer that emits nothing is indistinguishable from a quiet room.
6. Tests seen to fail: the ego-compensation drops a head-turn clip and
   passes a person-moves clip on synthetic frames; a one-frame clip is
   dropped; novelty on an empty ring is 1.0; the emit threshold.

## Part C: the consumers

1. The room block: the old renderer's "Happening" block (perception.md
   section 9, off by default) carries the top events by salience within
   360 s with the 0.6 Jaccard dedup; on by this task, its token cost in
   the volatile tail measured as the gist line's was (results 40).
2. Activity novelty (mind-faculties section 23) fed as A.3 decided.
3. The console shows the last events with their keyframes (a Phase 7
   item if it does not fit this task; named either way).

## Part D: the first night

1. Publish at the quiet gate; run for one evening with Ryan in the
   room doing ordinary things, and one night with the room empty.
2. Read: events per hour, the trigger split (motion against low-fire),
   the describe and emit rates, clips dropped for ego-motion, the
   salience distribution, the novelty ring's behaviour over the night,
   the VLM's cost in tokens and seconds per clip and its effect on TTFT
   during a turn (the yield rule's numbers), and the ten highest-
   salience events read against what Ryan says he did.
3. Ryan's one judgement, asked once: do the events read as what
   happened, and did anything it named surprise him.

## Out of scope

Curiosity mints and the proactive tick (behaviour after the full
stack); the depth camera (Phase 6); any change to the gist beyond the
block it shares; sleeping (task 43).

## Rules

CLAUDE.md's, all. The robot's live session is never a bench; the VLM
calls carry tier and priority and yield to speech; every count with its
query; a rule that cannot be exercised before the night is recorded
untested; the old app's values are carried where marked carry and
re-derived where marked re-derive, never guessed; one line to the
planning session per push meant for Ryan.
