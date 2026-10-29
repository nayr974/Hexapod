# CURRENT: the live state, the queues, the open items

Rewritten by the planning session at every change; never appended. History is
`docs/HANDOFF-PLANNING-SESSION.md` (the CURRENT of 2026-10-23 to 10-29 is
archived at its end); the rules are `CLAUDE.md` (already in every session's
context, never re-read); the architecture is `docs/architecture/personality.md`.
A subagent reads ONLY its box's queue below and its brief. Compacted 2026-10-29 04:25Z
on Ryan's word (tokens).

## The robot (2026-10-29 14:22Z)

- gx10-1 (Etc/UTC): brain live tree 56f3bfd6 since the 14:11:14Z restart (child
  pid 3711371; 55 code paths, 18/18 `.pyc` in force, first minute 4 WARNING
  0 ERROR, quiet gate OPEN on all five clauses); perception since 2026-10-26
  05:15Z with the 275 camera ladder ARMED. IN FORCE: 292 (one Roon client per
  core, storm gone), 288, 293 one-call TRACK play with `play_key` by title,
  289 (glances are arms), 295 step 1 (arm-ness is the writer's field), 294
  (quiet gate clause 2 by tail; a tool, so in force at the pull), 296 (the
  reply window waits for the robot's speech END, 94 s floor), 297 (the
  second-pass clip starts at speech onset), 287, 284, 285 (Granite fp8 second
  pass). HIS WORD at 18:40Z: the phantom "thank you" SURVIVES 297, now as a turn of
  its own two seconds before his real words (answered by the robot), and his
  real words were labelled `speaker_1`, not `you`; brief 301 reads those rows.
- ON ORIGIN, NOT IN FORCE (next restart): 295 step 2 (c1a6e413: `GLANCE_CAP` 9
  from the census, inert at today's load, `open_by_budget` on every decay row;
  the fourth budget's drops no longer read `other`); 293's album leg (1ba4ad2d): one call
  plays an ALBUM by its own descent; an ARTIST plays by `Shuffle` with the
  reply saying so; the tool's prose names the row fields the answer really
  carries (`offered`, `action_fired`). 289 part 4's census on the new child (twice, 313 s apart,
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

1. 301 (HIS ASK, ahead of the queue): the 18:40Z phantom "thank you" and the
   `speaker_1` label on his next words, read from the store by key name;
   read-only; verdict on the author, the occasion, whether 297's fix fired.
2. Decision 116 (Ryan, 2026-10-29 17:39Z: "yes lower it to 1.0s"): `BRAIN_FIRST_CLAUSE_MIN_S=1.0`
   in `brain.env` is RYAN'S LINE (gx10-1's classifier refuses the file as a
   secret store; the exact edit is in his hand in gx10-1's session); on his
   "written", gx10-1 restarts once more, reads the value back from the child's
   environ by name (21 chars), results 291 step 3. 293's album leg and 295
   step 2 are publishing in the 17:19Z restart.
3. 249's data half; 248 step 3.
4. 292's RSS read at +24 h on child 3711371 (one tool read, short output:
   RSS, threads, storm-row count), appended to results 292; the row 1187
   question is CLOSED (an artist page; album leg built).

## Queue, gx10-2 (code for brain, mind, social, perception, tools; its own units)

1. 300: the robot's voiced verdicts become tastes and opinions (the miner's
   classifier on the decision service, a 15-min job behind
   `BRAIN_MIND_TASTE_VERDICTS`, a minted verdict also calls `opinion_add`).

## Open on Ryan

- The 113 delete of the 25 old object curiosities (gx10-1's script, refused by
  its classifier; his to approve or run).
- His word, still owed after the batch restart: whether the robot keeps
  listening through his quick replies; album and artist play. GIVEN 18:40Z:
  the phantom is not gone (301).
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
