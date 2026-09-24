# Task 80: the head trim, redesigned from live onsets (gx10-1)

Box: **gx10-1**. Written 2026-09-24 by the planning session AS THE
RECORD of a task ordered by message on 2026-09-23/24 (the work began
before this file existed; the protocol audit of 2026-09-24 04:4xZ found
the brief missing). What follows is what was ordered, in the order it
was ordered, with the results that changed it.

## Why

The brain-side head trim (task 74's design, live 19:07:21Z to 22:52:13Z
on 2026-09-23) removed the speech engine's leading silence per clause
and cut into soft-starting words on Ryan's replies ("many small gaps",
"a gap plus a clipped word"); it is OFF (`BRAIN_CLAUSE_TRIM_HEAD=0`).
Its first-audio gain (the engine's ~450 to 990 ms head on every clause
and every reply's first clause) is owed to a design that never cuts
speech. Task 85 (gx10-2) then established the head is the talker's own
onset behaviour: not the reference clip's leading silence (80 ms), not
an engine-appended silence (dead code on the live path), not the stored
prompt (121 frames, the clip's exact length). The brain-side trim is
the route.

## What was ordered, and what changed it

1. (2026-09-23 23:2xZ) Derive threshold, pre-roll and bound on a corpus
   of clauses shaped like Ryan's replies rendered by gx10-2, with zero
   false cuts on the corpus as the pass. gx10-2's corpus: 42 clauses,
   19 to 213 chars, soft openings, filler-dash openings, plain controls,
   lead-50 330 to 1,110 ms (`bench/80/gx10-2/index.json`,
   `PROVENANCE.md`: rendered on task 78's stand-in, the same image and
   weights as the live service in a different process, context_frames
   25, seed 1234, chunk_size 8).
2. (2026-09-24 01:5xZ) gx10-1 refused to derive on the corpus alone: a
   corpus whose onsets cross -50 and -40 dBFS within 10 ms cannot
   reproduce the live over-trims, so a pass on it is a check that
   cannot fail. The criterion became TWO populations: the corpus AND the
   27 live clauses trimmed between 19:07Z and 22:52:13Z
   (`head_trim_ms`, `onset_level_db`, `head_trim_bounded`), the live
   record binding.
3. (02:0xZ) The live record was read (`bench/80/gx10-1/
   live-trim-record.md`): `head_trim_ms` IS the onset position
   (byte-exact); near-floor firing is the detector's normal and
   conservative behaviour on this engine (41 percent with the hold off
   against 44 on); NO cut-limiting bound existed in the code (the
   1,200 ms bounded the scan; on the bound path nothing was cut; the
   scan ceiling was 1,280 ms and unbounded on a single-delivery clause).
   Three of the retraction's four stated reasons carried no verdict;
   Ryan's clipped-words report stands on its own (results 74 K).
4. (02:4xZ) STEP 1, live at 51134dc2 (brain restart 02:42:24Z, task 81
   riding it): two recording fields on every clause with the knob OFF,
   `onset_ms` (the detected onset whether or not the hold is on) and
   `head_max_db` (the loudest 10 ms frame among the bytes a trim would
   drop, needing a second measurement floor at -70 dBFS because
   `_frame_dbfs` short-circuited below -50 and returned None on exactly
   the frames of interest); a REAL cut-limiting bound; the cut made a
   fact about the waveform, not the transport (invariant across six
   chunkings, 72 of 72 byte-exact). `onset_ms` worked on the first live
   reply (451.5 / 481.5 / 521.5 / 531.5 ms, nothing cut).
5. The population gathers itself whenever the robot speaks, on the
   engine it actually uses, at zero risk to speech. No threshold is
   derived on a handful of clauses.

## What remains

- Gather until the live onset population is large enough that the
  false-cut rate of a candidate rule can be bounded (state the n and
  the bound before deriving).
- Derive threshold, pre-roll and bound on the live population, with the
  corpus as the secondary check: zero false cuts on both (a cut is
  false if any sample above -40 dBFS falls before the kept start), the
  largest first-audio gain among the rules that pass. The 330 ms end of
  the corpus and the soft openings are the binding cases; the greeting
  head (600 ms) and the filler-dash head (990 to 1,100) sit inside the
  bound.
- The knob back on behind the derived rule, one gated restart with the
  knobs printed, then Ryan's next replies read: first audio before and
  after, and his ear on clipped words.

## Record

`docs/results/80-head-trim-redesign.md` (owed); `bench/80/gx10-1/`
and `bench/80/gx10-2/`; `docs/rules/turn-latency-invariants.md` 8b
carries the head's origin and the trim's history.
