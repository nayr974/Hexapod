# 266: the reply window's first night, read from the store

**Serves `docs/architecture/personality.md` section 3** (addressing as a state;
rows 3.2 and 3.3 gain their first live figures; gx10-1 moves them). Box: gx10-1
(the store, read-only). Results: `docs/results/266-the-reply-window-s-first-night.md`.
A read brief: no restart, no knob, no turn to the robot's live session; a
docs-only landing needs no receipt. Nothing in it is a deafness claim: whether a
refused utterance was Ryan's is his word or a `person.enter` read with its
query, never timing (CLAUDE.md, 228).

## Why

260 went live at 3180c8d4, 2026-10-23 20:49:47Z (the 30 s reply window from the
end of the robot's speech, departure after 30 s of continuous absence, decay
waiting for the window, a confirmed dismissal over the name). Ryan's complaint
that opened it was three turns marked overheard right after a conversation. He
regression-tests in the morning; this is the read that tells him what the night
did before he asks.

## Steps

1. The window: from 20:49:47Z to the read's own `date -u`, bounded by the
   `brain_started` rows (two restarts since: 23:48:17Z and 01:40:18Z; each
   boot's first rows named). Bench sessions excluded by `session_id` first,
   the per-source breakdown printed (`source IN ('voice','web')` are his).
2. Addressing transitions by reason: every state row the addressing machine
   writes (its event names checked against the census first), grouped by
   from-state, to-state and reason (name, reply-in-window, decay, departure,
   mute, dismissal, silence), with counts and the newest stamp; `absent_for_s`
   at each departure close.
3. Turns: addressed against overheard against refused in the window, per
   source, with the query; for each overheard or refused turn in the two
   minutes after a robot sentence ended, the gap in seconds from speech end,
   as a list of gaps (not texts); any gap under 30 s on a turn later judged his
   is the finding and goes first.
4. Dismissals (261): every `TOLD_SILENT_PHRASES` candidate in the window with
   the engine's verdict and p, counts by verdict; whether anything closed.
5. The `/health.social.addressing` fields as they read now (state, open since,
   `absent_since`), in the same call as the sentence quoting them.
6. Results: the figures with their queries; rows 3.2 and 3.3 moved with the
   first live counts; the one sentence Ryan should read first, in plain words,
   at the top of the file.

Constraints: every query `SELECT`; `-m "not live"` in any test command; counts
and gaps by default, a line quoted only when a finding needs it (decision 107);
no docker, no Pi, no other box; report once at DONE in the fixed shape.
