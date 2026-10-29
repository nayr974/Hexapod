# CURRENT: the live state, the queues, the open items

Rewritten by the planning session at every change; never appended. History is
`docs/HANDOFF-PLANNING-SESSION.md` (the CURRENT of 2026-10-23 to 10-29 is
archived at its end); the rules are `CLAUDE.md` (already in every session's
context, never re-read); the architecture is `docs/architecture/personality.md`.
A subagent reads ONLY its box's queue below and its brief. Compacted 2026-10-29 04:25Z
on Ryan's word (tokens).

## The robot (2026-10-29 18:56Z)

- gx10-1 (Etc/UTC): brain live tree ef19b9d99 since the 17:24:00Z restart; the
  running child is 3966080 from the 17:50:44Z restart (moved no tree; it
  published decision 116's floor, `first_clause_min_chars` 21 read back by name
  from the environ); perception restarted in order each time (child 3966262),
  275 camera ladder ARMED; 5 WARNING 0 ERROR in each first minute. IN FORCE:
  decision 116 (first-clause floor 1.0 s), 295 step 2 (`GLANCE_CAP` 9, live and
  inert: 1 open glance; `open_by_budget` first row 17:28:59Z), 293's album leg
  (album by descent, artist by `Shuffle`; its first rows ARRIVING, 0 of 339
  roon rows carry `offered`), 292 (one Roon client per
  core, storm gone), 288, 293 one-call TRACK play with `play_key` by title,
  289 (glances are arms), 295 step 1 (arm-ness is the writer's field), 294
  (quiet gate clause 2 by tail; a tool, so in force at the pull), 296 (the
  reply window waits for the robot's speech END, 94 s floor), 297 (the
  second-pass clip starts at speech onset), 287, 284, 285 (Granite fp8 second
  pass). HIS WORD at 18:40Z and 301's reading (ccb054e09): the phantom "thank you"
  was a second-pass turn with NO speech under it (clip 2.944 s, streaming text
  empty, VAD peak 0.0018 against 0.5; the unmute 113 ms earlier was the
  occasion); 297's trim fires only when a VAD onset exists, so two of his 16
  turns were back at the 60 s cap; `speaker_1` is the raw engine tag on 43 of
  his 45 voice turns and the console renders an EMPTY tag as "you". 302 (a9e4e393b, 23 pinning tests): nothing on the second-pass path
  tests for speech presence and `_emit_final` runs the second pass BEFORE
  `has_speech`, so an empty streaming final still becomes a turn. Fix: 303.
- ON ORIGIN, NOT IN FORCE (next restart): 303 (ceea84395, LIGHT green: the
  second pass commits no turn when the streaming pass heard nothing and no VAD
  frame crossed threshold; a clip with no onset is bounded at 10 s, a MARGIN
  not a measured bound; the console renders the binding, never "you" from an
  empty tag); 300 (95575928: the verdict miner's
  classifier on the decision service, a 15-min job behind
  `BRAIN_MIND_TASTE_VERDICTS`, default off; a minted verdict is also an
  opinion; the service is deterministic, so 300's repeat clause is not
  evidence; verdict floor 0.0). 291 step 4 FIRST PARTIAL (c4dbb254, n=10 of his replies
  after 17:50Z against 24 before): the first-clause leg fell 306.6 to 114.8 ms
  median and 2,207 to 319 ms p95; text to first audible 1,073 to 914 ms median,
  2,956 to 1,261 ms p95; TTS first byte flat at 587 ms. His word on the lag is
  still owed; the window closed at his 18:56Z mute.
  289 part 4's census on the new child (twice, 313 s apart,
  identical): 32 `curiosity.view.*` rows, 26 archived, 5 resolved, 1 OPEN; the
  reflective budget holds 8 of 10, so the predicted shed of 32 is refuted and
  295 step 2 sizes the glance cap from that census. The Roon leak is CLOSED (292:
  0 storm lines over 13 h 21 m across three children against 411,270 cycles
  in an equal pre-fix window; threads plateau at 71 on both children); RSS
  trend OPEN at +30 MB/h, bounded at +3 h, the +24 h read queued. The TTS first byte's tail is
  the service's own, not contention (299: no second pass or decision call
  overlapped it on 30 turns; 291 had compared a brain-side quantity to a
  service-side one); with `chunk_size` spent the speech lag's remaining lever
  is the first-clause floor, decision 116.
- gx10-2 (America/Vancouver): decision service, STT (Nemotron streaming :18801,
  Parakeet :18804 still up), Granite `stt-granite.service` :18806 keyed, TTS.
  No live store; its units are symlinks into `deploy/gx10-2/`.
- The Pi (BST): body 0.8.10, camera 200; the way back is the app route then
  gx10-1's one root command (275).

## Receipts and holds

The mode is the classifier's (LIGHT or FULL; the reason line quoted in
results); a receipt announces one line and takes `refs/push-take/receipt-<box>-
<id>` on origin for its window; every push chain reads those refs; two greens:
the push that unblocks the most held work goes first, the other re-receipts on
the union. `make precheck` (247) is required to arm. A take ref's ABSENCE
reads both "not yet taken" and "released": a waiter watches the ref appear,
then go; an announce that outlives a refused arm is retracted (gx10-2, 13:05Z). 283 is on origin
(78e89fbb): the push gate remembers its pre-rebase base, and a LIGHT receipt on
gx10-1 runs no replay. RULED 2026-10-29 12:40Z: the announce line is sent AFTER arming,
so it carries the classifier's mode (`--hold-from` records it); "no mode
before arming" binds the brief, not the announce.

## Queue, gx10-1 (brain box, store, Pi link, Tier A)

1. 303 step 4 (HIS ASK: the phantom): ONE gated restart publishing 303 and 300
   together; the step line names the span and code paths; the first rows as
   303's step 4 lists them (no second-pass turn with `streaming_chars` 0 after
   the restart, no capped clip among turns with no onset, the `stt_source`
   reason rows by count), appended to results 303; 300's knob stays off.
2. 300's 3.1
   part arm A: twenty of the robot's own spoken lines by id for gx10-2 (no
   store there), the run itself at the restart that publishes 300.
3. 249's repair on the ruling AMENDED 20:30Z on gx10-2's reading (232's 6.2
   answered: `abandoned` means a leg that used its last offer, false on a leg
   never offered): both legs take the NEW terminal state `retired` ("predates
   the retry mechanism, will never be offered"), `--state retired`, each with a
   `retired_reason` naming the repair, this ruling and its reading ('held',
   nothing answered, becoming@2026-09-28; real 904.6 s timeout,
   people@2026-09-12); no re-offer. The word is added to `nightly.py`'s
   `STATUS` map and every reader that enumerates states is read for it (a
   fold over states asserts unknown == 0) in the same landing, so the row is
   legible, not a stranger; dry run against the archive first. Then 248 step 3.
4. 292's RSS read at +24 h on child 3966080 (born 17:50:44Z) (one tool read, short output:
   RSS, threads, storm-row count), appended to results 292; the row 1187
   question is CLOSED (an artist page; album leg built).

## Queue, gx10-2 (code for brain, mind, social, perception, tools; its own units)

1. 304: the speech engine's first chunk on its own box (can the engine ramp
   `chunk_size`; a smaller FIRST chunk benched against 8 with 291's method and
   a pre-registered threshold; the whole-synthesis lock counted over the log).
   From results 299's 5 and 7 parts.

## Open on Ryan

- The 113 delete of the 25 old object curiosities (gx10-1's script, refused by
  its classifier; his to approve or run).
- His word, still owed: does speech start sooner since 17:50Z (the rows say the
  worst 5% fell from 3.0 s to 1.3 s on ten replies); does the robot
  keep listening through his quick replies; album and artist play by name.
  GIVEN 18:40Z: the phantom is not gone; cause found (301), fix is 303.
- `BRAIN_MIND_TASTE_VERDICTS=1` in gx10-1's `brain.env` once 300 is published:
  the robot starts forming likes and opinions from what it says (default off).
- The standing five (coherence read at 194 stage 4; a read of 4.1; the stare
  after 226/227; the cone's table; the mute after 228's week).

## The sessions' addresses (ONE SUBAGENT PER BRIEF, decision 114 as amended)

Bridge ids are the only addresses: gx10-1 `bridge:session_01PMYJxsQ2drCKYRjkU1Rofn`;
gx10-2 `bridge:session_01SEVpwNTsJNyVBhnjDs8WZ4`; planning
`bridge:session_01GtbFi1YAUkEwi5Sfh9GDhA`. A send that reports success is not a
send that was read.

## Standing orders in one place

Downtime is never a concern and nothing operational waits on his word (decision
115: brain restarts always allowed; a worker's classifier refusal is answered
in that session). He talks to the robot only when directed to test. Fix the
bug, not a workaround. No excessive instrumentation. TOKENS: a subagent's
prompt is its brief path and this file's queue section, never CLAUDE.md (already
loaded) and never a results file it does not need; a results file is under 300
lines with raw material under `bench/NN/`; a read repeated twice becomes a tool
with a short output; the parent loop sends the DONE text and nothing else; the
planning session records once per landing.
