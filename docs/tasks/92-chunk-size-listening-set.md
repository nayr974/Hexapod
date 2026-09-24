# Task 92: chunk_size by ear, and by the buffer (gx10-2, TTS stand-in)

Box: **gx10-2**. Written 2026-09-24 by the planning session from the
turn-latency architecture draft's item 6 (`docs/tasks/drafts/
turn-latency-architecture.md`, the option "chunk_size 4"), results 72
Part B (`:41-43`, the chunk_size table: first byte 226 ms sooner at 4)
and results 78 (the levers around it null; the stand-in recipe). Ryan's
standing item: "the chunk pick by ear, no hurry" (handoff 2026-09-23
morning list, item 3).

## Why

The live TTS runs `chunk_size` 8 (`deploy/tts-qwen3-vc/voices.json`).
Results 72 measured 4 as 226 ms sooner to first byte, and the draft
names the trade: smaller chunks mean more, smaller writes into the Pi's
speaker buffer and a thinner margin against underruns, which body 0.8.4
counts as `underruns_speech`. Nobody has heard 4 against 8 on the same
clauses, and the underrun side has no number. Task 78's corpus (42
clauses shaped like the robot's replies, `bench/80/gx10-2/index.json`,
rendered at chunk_size 8, seed 1234) is the material.

## Part A: the listening set (no window needed beyond the stand-in's load)

A.1. On the TTS stand-in (task 78's image and weights, its own port,
never :8013), render twelve of the corpus clauses (four short 19 to 60
chars, four medium, four long to 213; the filler-dash and soft-opening
cases among them) at chunk_size 4, 8 and 16, same seed, same
context_frames. Per render: first byte ms, per-chunk arrival stamps,
total ms, audio seconds, the cumulative buffer minimum against real time
(results 78's instrument), the 1 Hz record beside it.

A.2. The listening set for Ryan: the 36 wavs under
`~/bench-archive/92/` (not `bench/`), named by an opaque id with the
key in a separate file he opens after listening, plus one concatenated
"A/B/C" file per clause so he can hear the three back to back. The
question he answers, written into the results before he hears them: for
each clause, which of the three sounds most natural, and whether any is
audibly worse (clicks, gaps, pitch steps at chunk seams). Pass line: no
setting is marked audibly worse on more than one clause of twelve; among
the rest the pick is his.

## Part B: the buffer side, by arithmetic and by the corpus

B.1. From A.1's per-chunk stamps: for each setting, the arrival cadence
against playback, the minimum lead the Pi's buffer would hold at the
live `SPEAKER_HIGH_WATER_S` 3.0 and `SEND_AHEAD_MAX_S` 2.0 (the brain's
send-ahead bound, live since 2026-09-24 04:35Z), and how many chunks per
clause arrive after their playback time would have begun if the first
byte were played the instant it arrived. This is the underrun exposure
the setting carries before the Pi's own jitter is added; state it as a
bound, not the live rate.

B.2. A table by setting: first byte p50, chunks per clause, chunk
seconds, minimum lead, late chunks; the plain statement of what 4 buys
and what it risks, with the live rate left to body 0.8.4's
`underruns_speech` after any change (a change is gx10-1's and a separate
brief; nothing live changes here).

## Hazards

Stand-in only; the live TTS, its unit and its voices.json untouched;
stopped by PID and removed at the close; no text of Ryan's (the corpus
is synthetic, task 80's PROVENANCE.md); `bench/92/` under 5 MB with the
wavs in the archive; the 1 Hz record beside every render.

## Record

`docs/results/92-chunk-size-listening-set.md`, with Ryan's answers added
as a dated section when he has listened.
