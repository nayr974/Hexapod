# CURRENT: the live state, the queues, the open items

Rewritten by the planning session at every change; never appended. History is
`docs/HANDOFF-PLANNING-SESSION.md` (the CURRENT of 2026-10-23 to 10-29 is
archived at its end); the rules are `CLAUDE.md` (already in every session's
context, never re-read); the architecture is `docs/architecture/personality.md`.
A subagent reads ONLY its box's queue below and its brief. Compacted 2026-10-29 04:25Z
on Ryan's word (tokens).

## The robot (2026-10-29 04:25Z)

- gx10-1 (Etc/UTC): brain live tree de317175 + 290 step 4's span (restart
  03:23:03Z, 23 tools, `roon_play_music`); perception since 2026-10-26 05:15Z
  with the 275 camera ladder ARMED. Live since the 02:46Z and 03:23Z restarts:
  292 (one Roon client per core; the storm is gone, verdict at +30 min), 288
  (the engine boot read tails past the power-cut line), 293 one-call TRACK
  play, 287, 284, 285 (Granite fp8 second pass, deadline 1,000 ms). ON ORIGIN,
  NOT IN FORCE: 289 (glances are arms), 295 step 1 (arm-ness is the writer's
  field), 294 (quiet gate clause 2 reads the serve line by tail). Every brain
  restart publishes them.
- Known faults, measured: the robot's 30 s `unanswered` window closes before a
  long answer ends, so a quick reply of Ryan's is filed overheard (296, fix on
  gx10-2); Granite's clip is every mic frame since the previous final, up to
  60 s, which makes phantom heads like "Thank you" (297, fix on gx10-2); an
  ARTIST's action page offers `Shuffle` and `Start Radio`, no `Play Now` (row
  1187, a real absence); an album PLAYED by browse key (row 1190, Harvest),
  its action titles unrecorded; nothing fired Shuffle. The album leg is
  unblocked (293 corrected); `play_key` chooses by title and records what it
  offered (built, 6d9bf6ab; live at the next restart). Threads on the 03:23Z child are
  UNMEASURED against a steady state: 292 step 4 reads +1/+3/+6 h.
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
the union. `make precheck` (247) is required to arm. 283 is on origin
(78e89fbb): the push gate remembers its pre-rebase base, and a LIGHT receipt on
gx10-1 runs no replay. RULED 2026-10-29 12:40Z: the announce line is sent AFTER arming,
so it carries the classifier's mode (`--hold-from` records it); "no mode
before arming" binds the brief, not the announce. The quiet gate's clause 2 shuts on two
stale 2026-10-26 runs until 294 is live; the ruled exception is recorded.

## Queue, gx10-1 (brain box, store, Pi link, Tier A)

1. Results 289 part 4's per-budget census at the next restart.
2. 298 (283's Makefile test inherits the receipt's exported `REPLAY_GATE=0`, so
   EVERY LIGHT receipt on both boxes is red; fix in the test), pushed with 294
   (code c2189fef) on one receipt.
3. 292 step 1 (the storm's shape from the log) and step 4 (threads at
   +1/+3/+6 h on the current child).
4. 249's data half; 248 step 3; 291 step 1 (the text-to-audio lag decomposed
   on his turns).
5. Publishes as gx10-2's landings arrive (one restart per batch; the step line
   with span, `.pyc` reads, first rows): 289 + 295 + the play_key fix + 296 +
   297 together when ready.

## Queue, gx10-2 (code for brain, mind, social, perception, tools; its own units)

296 STEP 2 DONE (91629276; gates296a LIGHT, 16 paths): the reply window was anchored on the END of the robot's PREVIOUS reply and nothing told it a sentence had started, so during a long answer it expired mid-sentence; now the speaking predicate has a producer, no close reads the window while the robot speaks, and the length is `REPLY_WINDOW_S = max(30, 94.344)` s, the floor from his 10 measured reply gaps (4.4 to 29.7 s) against an empty band to 300 s (results 296's 7.2 part); the recorded exchange is refused pre-fix and taken post-fix. 293 parts 1 and 3 DONE (6d9bf6ab). Both ride gx10-1's next restart. BOTH BOXES HIT RYAN'S WEEKLY USAGE LIMIT about 05:45-06:50Z (agents killed after green receipts, before their pushes; reset 08:00Z; parents pushed the certified trees). 1. 297 step 2 (running): the `unanswered` window anchored on the robot's speech END, its
   length a floor from his reply-gap distribution (results 296).
2. 297 step 2: the second-pass clip starts at the streaming pass's speech
   onset, the buffer reset at each final (results 297).
3. 293's album leg (unblocked, 293's correction of 04:28Z): the one-call album
   walk makes `play_key`'s descent, records `offered`; artist play is `Shuffle`
   by title with the reply saying so.
4. 295 step 2 (the glance budget), once results 289 part 4's census lands.
5. 291 step 2 (`chunk_size` 8 to 4), once results 291 part 1 lands.

## Open on Ryan

- The 113 delete of the 25 old object curiosities (gx10-1's script, refused by
  its classifier; his to approve or run).
- His word on: names coming through since Granite; music play after the album
  leg; the listening window after 296 lands.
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
