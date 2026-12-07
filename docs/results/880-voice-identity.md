# 880: voice identity (TitaNet-Large vs WeSpeaker ResNet) -- STOPPED: not a test

Brief 880, gx10-2, 2026-12-07 19:57-20:00Z. gx10-1 read only (`sqlite3 -readonly` / `python3 -I -` on stdin
over `ssh ryan@192.168.88.1`, `file:...hexapod.db?mode=ro`). **Verdict: the kept audio holds fewer than two
other real voices, so per the brief neither arm was run.** No weights fetched, WeSpeaker not installed, no
container started, nothing written outside the work dir and the scratchpad. Raw: `bench/880/raw/` (counts
only: no audio, no transcript text, no embeddings).

## What audio is kept, and for how long

The gateway's clip ring (`brain/gateway_voice/clip_ring.py`, brief 428/437): one 16 kHz mono 16-bit WAV per
voice capture, `BRAIN_VOICE_CLIP_DIR=/home/ryan/voice-clips` on gx10-1, named `<turn_started_utc>_reachy.wav`,
oldest removed first. On 2026-12-07 it held **1000 clips, 2026-12-06T03:10:11.622Z to 2026-12-07T18:13:57.820Z**
(about 39 h at today's talk rate; the bound is the count, not time). The bench used the planner's copy at
`/home/ryan/bench-archive/880/clips/` (gx10-2, dir 700, files 600), deleted at the end.

## The join (clip -> turn -> face)

`bench/880/dump.py` and `dump2.py` (run as `ssh ryan@192.168.88.1 'python3 -I -' < dump.py > dump.json`) read
`turn_marks`, `turn_admitted`, `turn_null_run`, `turn_dropped` ledger rows, `turns` and `speaker_bindings`
from 2026-12-06T02:00Z. `python3 -I bench/880/join.py`, then `classify.py`, then `tally.py > raw/counts.json`.

- clip file -> `turn_marks` row by `basename(clip_path)`: 992 of 1000 (8 files have no row naming them).
- `turn_marks.run_id` is null on 971 of the 992, so run_id cannot carry the join. Used instead: the `turns`
  row (role user, session `reachy`) within 3 s of the marks row whose text equals the marks' `second_text` or
  `first_text` (else contains it); the turn row lands ~10-80 ms before the marks row. 44 more lost here
  (10 of them second-pass errors).
- turn -> binding: `speaker_bindings.key = speaker_epoch:turn_seq:speaker` -> `name`, `face_id`, `bound_by`.
- presence: `turn_admitted.n_present` (by `turn_id`) for admitted turns; for overheard turns (no admitted
  row) the `turn_null_run.n_present` written <0.5 s before the turn row.
- Joined: 948 of 1000. Lost: 52 (8 no marks row; 44 no turn row). In the table below 9 of the 52 (second-pass
  error, no text) are counted under "no text", the other 43 as "not joined".

## Population

| kind (exclusive, `raw/counts.json`) | clips |
|---|---|
| HIS: `voice`, bound to his face (`450ed9`, `bound_by face`), n_present 1 | 209 |
| his face, `overheard` (not addressed to the robot), n_present 1 | 265 |
| unbound or `standing_*` binding, n_present 1 (voice 77, overheard 254) | 331 |
| unknown voice: n_present 0 (overheard 120, voice 14) | 134 |
| media: song lyrics, overheard while Roon played | 6 |
| robot's own voice coming back (candidate) | 1 |
| no speech (`second_pass_no_speech`) 2 + no text (`second_pass_error`, empty, unjoined) 9 | 11 |
| not joined | 43 |

HIS by length: <2 s 76, 2-4 s 103, >4 s 30 (`tally.py`, WAV frames / rate).

**OTHERS as the brief defines them:**

- Turns bound to another face: **0**. Every face binding in the window is face `450ed9` (his; `face_ids_bound`
  in counts.json); the two face bindings with a null name are also `450ed9`.
- The 12-06 game stretch (Allison, Rosa, 02:47-03:09Z): **0 clips** before 03:10:00Z. The first clip is
  03:10:11Z. The 03:10-03:15Z tail holds 23 HIS clips (he addresses both girls by name) and 16 others, all
  under 3 s, with no face of theirs bound (`speaker` null or `standing_nobody`); which, if any, are a girl's
  voice cannot be told from the store. Not a labelled population.
- Overheard while media played: how it is known -- `integration` `scrobble` rows (Roon, zone `Office`), 9 tracks
  2026-12-06T16:37:27Z-17:12:50Z (`bench/880/raw/scrobbles.txt`). Window used: first scrobble -60 s to last
  +7 min. 16 clips fall in it: 9 are his addressed turns, 1 is his overheard line; **6** (17:14:52-17:15:59Z,
  overheard, n_present 1) are lyrics of one song, told apart by their second-pass text against his. Four of
  the six were bound to his face. One recorded singer, not a person in the room.

So: zero labelled other real voices; at most one recorded voice. Below the brief's two: **not a test, stopped**.

## What the kept clips hold that is not him (for planning: what would need recording)

| kind | clips | how told apart |
|---|---|---|
| media / music | 6 | in the scrobble window and the text is song lyrics (1 song); no other media source is logged |
| robot's own voice back | 1 candidate (0 confirmed) | text >=80% of the words of a robot reply in the prior 60 s; not confirmed by ear |
| unknown voices (n_present 0) | 134 (overheard 120) | `turn_null_run`/`turn_admitted` n_present 0; their texts read like him out of view, but no label says |
| no speech | 2 (+9 second-pass errors with no text) | `stt_source` |

Nothing in the window labels a second live speaker. A test needs turns of at least two other people bound to
their own faces (or held present and named), or a recorded session of them, kept past the ring.

## Not done (the stop)

Neither arm ran: no TitaNet-Large, no WeSpeaker ResNet221/293, no weight fetch, no `docker run`, no strace,
no `benchguard`. The per-arm table (accepted / others accepted / last-three average / ms / memory) is empty.

## Audit row

No audit row in `docs/architecture/personality.md` changed: this measurement stopped before either arm ran, and no voice identity exists to record.
