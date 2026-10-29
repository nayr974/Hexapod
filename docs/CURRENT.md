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
  field), 294 (quiet gate clause 2 reads the serve line by tail), 296 (the
  reply window waits for the robot's speech END; 94 s floor), 293 parts 1/3
  (`play_key` by title). Every brain restart publishes them. 298 (the Makefile
  test scrubs REPLAY_GATE and MAKEFLAGS) is IN FORCE for every receipt.
- Known faults, measured: the robot's 30 s `unanswered` window closes before a
  long answer ends, so a quick reply of Ryan's is filed overheard (296, fix on
  gx10-2, built 91629276); Granite's clip was every mic frame since the
  previous final, up to 60 s, which made phantom heads like "Thank you" (297,
  built 48c9ce7a: the clip starts at speech onset; 14 of 31 pre-fix clips
  carried a head, 0 of 35 after, results 297 part 8); both live at the next
  restart; an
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
the union. `make precheck` (247) is required to arm. A take ref's ABSENCE
reads both "not yet taken" and "released": a waiter watches the ref appear,
then go; an announce that outlives a refused arm is retracted (gx10-2, 13:05Z). 283 is on origin
(78e89fbb): the push gate remembers its pre-rebase base, and a LIGHT receipt on
gx10-1 runs no replay. RULED 2026-10-29 12:40Z: the announce line is sent AFTER arming,
so it carries the classifier's mode (`--hold-from` records it); "no mode
before arming" binds the brief, not the announce. The quiet gate's clause 2 shuts on two
stale 2026-10-26 runs until 294 is live; the ruled exception is recorded.

## Queue, gx10-1 (brain box, store, Pi link, Tier A)

1. THE BATCH RESTART, NOW: one gated brain restart publishes 289, 295 step 1,
   293 parts 1/3, 294, 296 and 297 (all on origin at b4c05ee4 or earlier);
   step line with span, `.pyc` reads, first rows, `stt_source`; then results
   289 part 4's per-budget census on the new child. The album leg rides the
   next restart.
2. 292 step 1 (the storm's shape from the log) and step 4 (threads at
   +1/+3/+6 h on the current child).
3. 249's data half; 248 step 3; 291 step 1 (the text-to-audio lag decomposed
   on his turns).

## Queue, gx10-2 (code for brain, mind, social, perception, tools; its own units)

1. 293's album leg (unblocked, 293's correction of 04:28Z): the one-call album
   walk makes `play_key`'s descent, records `offered`; artist play is `Shuffle`
   by title with the reply saying so.
2. 295 step 2 (the glance budget), once results 289 part 4's census lands.
3. 291 step 2 (`chunk_size` 8 to 4), once results 291 part 1 lands.

## Open on Ryan

- The 113 delete of the 25 old object curiosities (gx10-1's script, refused by
  its classifier; his to approve or run).
- His word on, after the batch restart: whether the phantom "Thank you" is
  gone, whether the robot keeps listening through his quick replies, names
  since Granite; music play after the album leg.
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
