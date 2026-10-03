# Task 135: C1 openness and focus, C2 answering (code and tests on gx10-2; landed by gx10-1), plus the brain side of "what reached the room"

**Box:** gx10-2 builds; gx10-1 lands. **Written:** 2026-10-02T11:4xZ by the
planning session. **Results:** `docs/results/135-openness-and-answering.md`;
raw under `bench/135/`. **Packages:** plan C1 and C2
(`docs/architecture/social-autonomy-plan.md`), design 3.1, 3.3, 3.4.

## Part A: C1 and C2 as the plan writes them, with four deviations fixed by tonight

Build to the plan's C1 and C2 text (files, rows, rules, tests, knobs), each
citation re-read before use, with these deviations, which are rulings already
taken and recorded in brief 130 and RYAN-DECISIONS 32 to 34:

1. **The Explore bands are Ryan's.** `EXPLORE_PERIOD_S` is (8.0, 20.0) and
   the explore slew 17.5 deg/s (`ORIENT_SLEW_DEG_PER_S` 35 for the reflex) as
   of 2026-10-02; C1's "check-ins every 30-90 s rising to 60-120 s" is taken
   as written for the check-in, but the explore cadence underneath is the
   halved one, not the plan's, and the focus table's `Explore` row names the
   live constants rather than restating numbers.
2. **Rest scales and then silences every idle policy** (s2.3, RYAN-DECISIONS
   33): `rest_factor = 1 - depth` on the in-process `RestScalar`, nothing
   pushed at `resting`, `Orient` off at resting. C1's glances-aside and
   check-ins inherit the same factor; C2's "no act while `speaking` or
   `resting`" is the same gate, read from the same scalar, never from the
   `body.rest` row.
3. **The attentive opening carries its hold** (131: >= 10 s not attentive,
   then attentive held >= 5 s); C2's "attentive episode start -> Glance" fires
   on the OPENING row, never on the raw flip, so the ~100 flips an hour never
   reach the policy.
4. **`interruptible` is a pass-through** (131 B1.1): C1 reads whatever the
   scene carries (a number today, a word if 132 re-asks it) and the openness
   table is written against the vocabulary, not a threshold at 0.5: a mapping
   from VALUES to openness with an explicit "anything else -> unknown" arm,
   never arithmetic on a float, so a word arriving later cannot compare as a
   string and land in whichever band `<` puts it (gx10-2's reading, ruled).

Knobs: `BRAIN_SOCIAL_MOMENT` (C1) and `BRAIN_SOCIAL_ANSWER` (C2), allowlist
form, default off; every helper that builds the brain's config sets them from
the live value (off). C1 lands with C2 in one gated brain restart on gx10-1,
after task 130's remaining measures and the scene's arming; until then both
are recorded as untested in the results. Nothing here speaks: C2's acts are
rungs 0 and 1 only (a glance, `emotion curious 0.2`), every frame through
`broadcast_robot`, `delivered` from the queued count, outcomes scored on
LEVEL for delivered acts only.

Tests as the plan lists them, under the repo's rules (fixtures by calling
the writers: the gateway's `turn_end` and speaking writers, the scene's
opening writer, the rest scalar driven through its own inputs; sequences not
predicates; a must-fail per guard with the mutation harness on a green
baseline and unique anchors; the moment row's clock fields derived from
`now`; `make test-clock` green; both row_keys modules in one commit; a
restart mid-withdrawal reloads withdrawn and its expiry).

## Ruled 2026-10-02 18:03Z: `interruptible` is telemetry; the `absorbed` arm comes out

The frames run (results 132, 711a25bf) found `interruptible` is a scale
(eleven distinct values over 40 with-person frames, p50 0.7) and not a
measurement: on nineteen byte-identical pairs it agreed with itself 3 of 19,
including 1.0 against 0.0. C1's pass-through stands (the scene carries what
the fold carries), but the openness table does not consume it: the `absorbed`
arm fed by `occupied` comes out of `openness_for` in one small commit
(gx10-2), the field stays on the scene row as telemetry, and the arm returns
only when a confirm across readings is shown to stabilise the number on the
duplicate-input arm. The enum (14 of 19) stays the openness table's input;
its discrimination is not established until a true empty-room control exists
(gx10-1's, from his next absence bounded by read events). 132's second prompt
patch is not needed for the binary reason; the brief's open question closes
this way instead.

## Part B: the brain side of "what reached the room" (results 118 8.5) -- RE-ASSIGNED to gx10-1 (2026-10-02 11:40Z)

My brief gave Part B to gx10-2 in the same minute gx10-1 had told it the brain
side was its own; both held rather than race (correct). RULED: Part B is
gx10-1's, because it owns the deploy that makes `played_s` real and the live
store in which the field's first rows are read; gx10-2 would be building a
consumer for a producer it cannot run. Both commits touch both row_keys
modules with different names; whoever lands second rebases onto the other's
key and re-runs the mirror test. gx10-2 builds Part A alone. The text below
is now gx10-1's specification, taken after the 0.8.7 deploy's step line.


Body 0.8.7 (task 134, on origin at 80216f2b) puts `samples_out` and
`played_s` on `speaker_report`. The brain side: `run_aborted.speaking_audio_ms`
(reads 0 today against audible speech) is replaced by the Pi's `played_s` for
the run, written by the same path that writes the abort row, with the field
renamed to say its source (`played_ms_pi`); the `turn_marks` or `tts_trace`
row that summarises a run's speech carries it too; and the console's turn
panel shows it beside `speech_outcome`. Fixture built by calling the body's
frame builder for `speaker_report`; the untidy case is an abort AFTER playback
completed (the old field 0, the new one the full length); a run with no
`speaker_report` reads `null`, never 0; the key in both row_keys modules.
Lands with gx10-1's next brain restart, whichever that is; nothing to arm.

**Part B rulings 2026-10-02 20:05Z:** (1) `played_ms_pi` is ADDITIVE and `speaking_audio_ms`
stays: it measures a different quantity (PCM handed to the speaking socket),
every earlier row means that by it and bench/83's in-flight lead derives from
it; the brief's "replaced" is withdrawn (the instrument-arriving fault). What
changed is which field answers the question, said in the comment. (2) The
summarising row is `turn_marks` (per reply, unconditional, already carrying
`pcm_seconds`, so sent-at-24kHz and played-at-16kHz sit on one row), never
`tts_trace` (knob-gated, clause-gated). (3) Absence is `null` with the
seen-to-fail beside it (`_float_or(..., 0.0)` against `_number_or_none`
asserted to disagree; a measured zero reads 0.0; the console cell tests
`== null`). Also found: `brain/body/v2.py` dropped `samples_out` and
`played_s` entirely, so the plumbing is part of Part B. The "results 135 s5"
citation was gx10-1's transcription of gx10-2's "results 134 section 5",
relayed unopened (its own correction); the note lives in results 134 and 118
8.5(b). **The "third row_keys claimant" framing was FALSE** (2026-10-03): no
commit touched either row_keys module between Part B's base and origin, 132
B2 had landed before Part B branched, and 135 A's constants live in
social/rows.py; Part B was the first claimant since 132 B2, found by the
agent running the one `git log` nobody had. The mirror test ran anyway (291
passed) and the verdict is stated. A predicted conflict that cannot happen
is a check nobody will believe next time.

**Part B ruling (2) REVERSED 2026-10-03 16:56Z, from the writers (gx10-1):** since the
04:42:22Z restart `body.speaker` has 12 rows, 12 with `played_s`, 12 with
`run_id`, written AFTER the drain; `turn_marks` has 12 rows with `played_ms_pi`
non-null on 0, because the speaker frame lands 1.5 to 2.0 s after the row is
written (r97fd202e8351: row 11:10:07.288Z, frame 11:10:08.821Z;
r844afa20cea4: row 11:13:58.256Z, frame 11:14:00.211Z). `session.py:4297`'s
guard ("a reply whose report has not arrived cannot be handed the previous
reply's figure") is right and its premise is every reply, not an edge case.
The owner's decision, accepted: `played_ms_pi` comes OFF `turn_marks` (a
summarising row is never updated after the fact, and a third home is not
invented); its one reader, `console/mind_views.py:439`, joins `body.speaker`
by `run_id`, the lookup it already does. The `run_aborted` site stays
(`engine.py:4962`: an abort after the audio finished has its report in hand,
a different ordering), UNVERIFIED: 0 `run_aborted` rows carry the key
all-time, said in the code and the results. Stated as a reversal of a landed
part of this task, not a fix: the design was sound and the ordering shows
only on a live reply. The `perception/row_keys.py:1328` comment re-word rides
the same commit, declared as a second unrelated edit.

## Not in scope

Rungs 2 and 3 (D3), the agenda (E), speech of any kind, the Pi.
