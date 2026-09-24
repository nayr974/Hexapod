# Task 75: the scene gist in flight when the robot starts to speak (gx10-1)

Box: **gx10-1** (perception runs here; the gist's Tier B call lands on
gx10-2's GPU, which the speech engine shares). Written 2026-09-23 by
the planning session from results 72 B.5/B.6 (gx10-2) and gx10-1's
consumer join (task 72 addendum, 11:3xZ). Runs after task 74; reads
first, the change only if Part A shows the harm on Ryan's own replies.

## What is known

- Tier B on gx10-2 receives one request every minute, all night, with
  nobody in the room: `perception.gist`, the perception tick's scene
  gist (`perception/src/perception/gist.py`, `GIST_EVERY_S = 60.0` at
  `:130`, free-running on the monotonic clock at `:614`, quantised to
  the 14 Hz tick; 306 prompt tokens every time, 38 to 108 completion
  tokens, 3.9 s p50 per call, about 3 s of GPU). It has its own
  `TierBClient` on `http.client` (`gist.py:457`), so it does not pass
  through the brain's model gateway and Tier B sees one model tag and
  one address for all consumers. 14 of 14 of gx10-2's starved
  syntheses matched a gist call, none unexplained.
- Its phase past the minute is NOT fixed: it drifts about 3.5 s per
  hour and resets on every perception restart (six anchors on
  2026-09-22 alone). Anything that dodges a clock window is wrong by
  tomorrow, silently. A hold or an abort is by STATE, never by phase.
- On gx10-2's bench (results 72 B.5), a synthesis that overlapped a
  gist call drained the speaker's buffer by up to 2.9 s at chunk_size 4
  and 1.7 s at 8, two orders of magnitude past anything the chunk size
  does. Overlap is necessary, not sufficient: where in the synthesis
  the contention lands decides the damage.
- The collision is already known to the code: `gist.py:78-100` names
  it, and task 36 Part B added `SpeechProbe` (`gist.py:596-602`), a
  yield so no gist call STARTS while a run is speaking or queued in the
  store. What the yield cannot prevent is a gist call already in flight
  when a reply starts: about 3.9 s of every 60, so roughly one reply in
  fifteen starts under a gist call, and its first clause's synthesis
  meets a busy GPU. B.5's syntheses were driven directly at the TTS
  and never appeared as runs, so the probe could not see them; the live
  exposure is the in-flight case only, and it is unmeasured on Ryan's
  turns.
- Ryan's ruling stands (2026-09-19): a voice turn may cancel a describe
  or a decode to avoid a delay of a second or more; event loss is
  acceptable; the bound is a turn delayed under 1 s.

## Goal

Measure whether gist calls in flight at the start of Ryan's replies
have harmed his first clauses, and if they have, cancel the in-flight
gist call when a voice run begins, so the speech engine has the GPU.

## Hazards

- Reads first; the change only after Part A. No request to Tier B or
  the speech engine from this brief; nothing to the Pi.
- Cross-box stamps are skewed by up to about 3 s (gx10-1's
  `started_at` ran 0.06 to 2.91 s AFTER gx10-2's accept on 5 of 14
  joins, not a constant). Never join the two boxes' clocks on a
  one-sided window; the brain's own ledger is used for Part A so no
  cross-box join is needed.
- The ledger's `model_gateway` rows (28,041 on 2026-09-23; 29,21x and
  rising by 2026-09-24, not a constant; the control is `json_type(json)`)
  hold `json` as a
  JSON-encoded STRING: `json_extract(json,'$.x')` is NULL on them
  silently; unwrap once with `json_extract(json,'$')` first, which is
  idempotent on the others. `gist_call` rows are written by
  `perception.gist`, so check them the same way before trusting a zero.
- A perception restart is a publish of the perception tree; the same
  rules as the brain's (clean tree, receipt, step line, unit settings
  read after install). The gist's anchor resets on restart, which is
  expected and recorded.

## Part A: the live exposure on Ryan's replies (reads)

A.1. For every voice run on `reachy` in the store with a `tts_trace`
(reason `audio_end`), determine whether a `gist_call` was in flight at
the run's first synthesis request: gist `started_at` to `started_at +
call_ms` overlapping the first clause's `t_request` to `t_first_chunk`.
Count in-flight against clear with the query. Expected order: about one
in fifteen.

A.2. For the in-flight population against the clear one, the first
clause's first-byte time (`t_first_chunk - t_request`) and the margin
into the second clause (the boundary margin of the task 71 addendum);
p50, p90, max of each, side by side, with n. If the in-flight first
byte is not materially worse (say under 100 ms at p50 and p90), the
harm is not shown on his turns and Part B is not taken; write that and
stop. If it is worse, the size of the harm leads the results.

A.3. The same split for the gist call's own outcome: how many gist calls
overlapped a reply at all, and of those how many the `SpeechProbe`
yield would have prevented had the reply been visible earlier (none, by
construction; state it so the next reader does not propose the yield
again).

## Part A result and two amendments (2026-09-23 22:15Z)

A.2's stop condition is NOT met (fca272ff): in-flight clause-0 first
byte p50 1,395.5 ms against 581.6 clear (+814 ms; p90 +2,864; n 12
against 565; three re-derivations; matched sign test p 4.9e-4; the
power line written first: MDE 264 ms, the effect three times it). The
margin cannot see it (a slow first byte raises the margin), recorded
in 8b. Amendments: (1) the live exposure is 1 in 48, not 1 in 15; the
phase-free 1 in 17 is reproduced by a 400-shift permutation null and
the `SpeechProbe` yield already removes 64 percent of it; (2) "no gist
starts during a reply" is FALSE: eight calls started 0.5 to 3.5 s into
a reply after its run reached FINAL with seconds of audio still to
speak, because the probe's third leg keys on `turns` and
`speech_outcome`, which are written at FINAL. So Part B has two
pieces: B.1 the abort on onset (held until gx10-2 answers whether Tier
B's vLLM aborts a running request on client disconnect), and B.2 a
gist must not START while the robot still has audio to speak, keyed on
the speech pipeline's own state (in-flight clauses or the last
`tts_trace` not yet at `audio_end`), never `turns` or
`speech_outcome`; if no such signal crosses the perception/brain
process boundary today, name the smallest one that would rather than
invent a proxy; the eight after-FINAL calls are the fixture; the wait
must not shift the grid. The `speech_outcome` stamp (an `updated_at`
or a ledger row) goes in if small, else an item. All 12 in-flight
replies predate the head trim; B.4's re-read groups on
`head_trim_ms is None`.

## Part B: cancel the in-flight gist on voice onset (only if A shows harm)

B.1. When a voice run is admitted on a session with a voice socket (the
same onset signal task 57 D uses on the brain's side), the perception
gist client aborts its in-flight Tier B request: close the `http.client`
connection so vLLM aborts the request on disconnect. Verify on Tier B's
side, with gx10-2's help through the planning session, that a client
disconnect does abort the request (its `/metrics` running count and
the log's abort line) rather than let it run to completion unobserved;
if vLLM does not abort on disconnect for this version, say so and the
plan changes (a shorter `max_tokens` for the gist, or the call moved
off the minute the robot speaks by state).

B.2. The aborted slot is skipped, not retried: `_skip_slot` semantics
(`gist.py:653-655`), so the grid does not shift and no burst follows a
reply. The ledger row for the aborted gist says `aborted_for_voice`,
the same designed-abort vocabulary the gate already excludes from
engine-side errors.

B.3. Tests: the sequence (a gist call in flight, a voice run admitted,
the abort observed, the slot skipped, the next slot on the grid) seen
to fail on the current code first; the whole perception tree green;
the brain's tree unaffected (grep for the signal's consumers).

B.4. Publish: perception restart at the gate with the step line; A.1 and
A.2 re-read after a day of Ryan's use, same queries, as the measurement.

## Record

Results in `docs/results/75-gist-in-flight-at-onset.md`; queries and
tables under `bench/75/`. The finding goes into
`docs/rules/turn-latency-invariants.md`: the gist as the once-a-minute
Tier B consumer, its drifting phase, the yield and its limit, the
in-flight exposure and (if taken) the abort.

## Done means

A.1 to A.3 with queries; either the written stop at A.2 or B.1 to B.4
landed with the restart step line and the re-read scheduled. Anything
blocked is recorded with why, and the brief stops there.
