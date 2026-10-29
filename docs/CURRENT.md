# CURRENT: the live state, the queues, the open items

Rewritten by the planning session at every change; never appended. History is
`docs/HANDOFF-PLANNING-SESSION.md` (the CURRENT of 2026-10-23 to 10-29 is
archived at its end); the rules are `CLAUDE.md` (already in every session's
context, never re-read); the architecture is `docs/architecture/personality.md`.
A subagent reads ONLY its box's queue below and its brief. Compacted 2026-10-29 04:25Z
on Ryan's word (tokens).

## The robot (2026-10-29 21:03Z)

- gx10-1 (Etc/UTC): brain live tree 0be721b14 since the 20:39:53Z restart (child
  4168949; span ef19b9d99..0be721b14, 23 code paths; perception child 4169137
  by its own `tick_started`; quiet gate OPEN on five clauses), 275 camera
  ladder ARMED. THE MIC IS OPEN (unmute 20:27:27Z). The restart fell in a
  29.6-min gap in his conversation, no turn cut. IN FORCE: 303 (first rows
  PRESENT, 11a2840cf: his five turns 20:58 to 20:59Z, 0 of 5 the phantom shape
  (293 of 2,057 all-time, 14.2%; a zero over five has a 47% chance with no fix,
  so the refusal branch is certified by 303's fixture, not yet by a live silent
  clip), VAD peaks 0.96 to 0.99 now written, bound
  `onset` on all five, the console paints Ryan on three face-bound turns where
  it painted `speaker_1` before; a day's table is the remaining read), 300
  (the verdict miner, KNOB OFF: `/health.mind.jobs.registered` lists 20 jobs,
  `mind_taste` not among them; the `jobs.mind_taste` row's `success` is the
  dead child's record), decision 116 (first-clause floor 1.0 s), 295 step 2 (`GLANCE_CAP` 9, live and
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
- ON ORIGIN, NOT IN FORCE (next restart, batched with whatever lands next):
  305 (c0c091812: `abandoned`'s definition widened in words; words only). 291 step 4 FIRST PARTIAL (c4dbb254, n=10 of his replies
  after 17:50Z against 24 before): the first-clause leg fell 306.6 to 114.8 ms
  median and 2,207 to 319 ms p95; text to first audible 1,073 to 914 ms median,
  2,956 to 1,261 ms p95; TTS first byte flat at 587 ms. His word on the lag is
  still owed. 304 (5ed8290cd): the first-chunk ramp is UNREACHABLE as a flag
  (`chunk_size` is a per-call constant in the vendored engine); the synthesis
  lock contended on 4 of 834 requests, median 719 ms when it did; `chunk_size`
  stays 8. The TTS first byte is now the lag's floor unless a two-call shape
  is designed.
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

1. 307: the first clause of a conversation block pays a cold connection to the
   speech engine (299's piece a: `first` p95 341 ms against `later` 14 ms);
   read the client and httpx's idle expiry, measure on his turns, fix in a
   worktree; publishes in tomorrow's restart.
2. 309 (a store read, ahead of the +24 h read): why the robot keeps raising
   the same topic unprompted (Ryan, 23:35Z); proposal rows against agenda
   idents, the inner voice's frame, one mechanism named, fix options listed.
3. RULED: 305 (and 306, 307 once landed) publish in ONE restart AFTER the
   +24 h read below, not before: the restart destroys the read's subject and
   nothing waits on 305's words.
4. At +24 h on child 4168949 (born 20:39:53Z; the subject is ANY post-292
   child, the fixed code, not the one first trended), one tool read: 292's RSS,
   threads and storm-row count, AND 303's day table (301's 16-row filter:
   phantom shape, capped clips with no onset, by count) (one tool read, short output:
   RSS, threads, storm-row count), appended to results 292; the row 1187
   question is CLOSED (an artist page; album leg built).

## Queue, gx10-2 (code for brain, mind, social, perception, tools; its own units)

1. 308: the census control bound is a space-stamped `datetime()` (every control
   16% too wide, 942 for 812); `window_cost.py` gains the tier clause.
2. 310: a topic he does not answer cools off (value halved per unanswered
   raise, pressure dropped, decaying back over a day; the same-day rule by
   subject; the inner voice told what it raised today). Reads results 309 first
   if landed. Ryan's design, decision 119. Step 8: curiosity salience half-life
   10 to 5 days (decision 120).
3. 311: expectation reaches the mind (decision 121): rhythm's ripened
   deviations and predict's fresh surprise become an inner-life trigger and
   frame line, and a sixth agenda writer (`expectation`, value 5, 30 min
   shelf); never speech directly. Build, not measure.

## Open on Ryan

- The 113 delete of the 25 old object curiosities: REAFFIRMED 23:35Z ("delete the
  25 old curiosities"); the write was refused by gx10-1's classifier and only his
  hand in gx10-1's own session (or at a terminal on the box) can run it; the
  planning session cannot relay a grant.
- HIS WORD 21:09Z on the phantom fix: "it seems good so far". The statistical
  read needs 20 of his turns on child 4168949 (p<0.05 against the 14.2% base
  rate); his ordinary use supplies them.
- HIS WORD 23:35Z: "The speech does start sooner" (decision 116's floor holds);
  "the robot's inner life is occuring much more often now"; but unprompted it
  "picks the same topic over and over" (brief 309). Still owed: does the robot
  keep listening through his quick replies; album and artist play by name.
  GIVEN 18:40Z: the phantom is not gone; cause found (301), fix is 303.
- `BRAIN_MIND_TASTE_VERDICTS=1`: NOT OFFERED. 306 landed (7cf2cae2b) and arm A'
  minted 0 of 20 verdict-bearing lines while its control minted 18 of 18: the
  CLASSIFIER is at fault, not the sample (results 306's 7 and 8 parts). A brief on
  the classifier's prompt is owed before the knob.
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
with a short output; the parent loop sends the DONE text and nothing else; a
subagent never messages the planning session; a receipt announces to the OTHER
BOX only; a wait is one sleeping command or a detached unit, never a loop of
calls; a brief past 150 calls says so in its DONE (decision 117); the planning
session records once per landing. BUILD, NOT MEASURE (decision 121, Ryan,
2026-10-30): a brief's acceptance is its tests and the wiring named; a census,
day table, after-read or bench arm appears in a brief only with its
justification written in the brief, and a worker adds none on its own.
