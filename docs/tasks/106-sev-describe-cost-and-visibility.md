# Task 106: SEV's describe cost and its invisibility to the ledger (gx10-1)

Box: **gx10-1**. Written 2026-09-25 by the planning session from results
100 Part F (d6a50aac). After task 104.

## Why

Results 100 Part F: 95 percent of the brain box's ambient Tier A traffic
is perception's SEV describe, which calls the engine through its own
stdlib `http.client` (`sev.py`'s `TierAClient`), never the model
gateway, so the gateway ledger under-reports its engine calls 4.7x (108
`perception.sev` rows against 500 calls in 68 minutes; a row is written
only when a describe yields an event). Of those 500 calls, 380 (76
percent) were `filtered_non_event`: about 25 minutes of Tier A time in
68 spent on calls that produced nothing, on the engine that serves
Ryan's voice. The rate is bounded by `COOLDOWN_S = 6.0` at 10 a minute
and reads 0.5 a minute idle, 7 to 10 under sustained motion, every day
since 09-19; it is not a fault and not an outage marker.

## Part A: the cost, measured

A.1. Over a full day from the store's `perception.sev` rows and the
engine's `_count` deltas by client (the `ss` sightings method Part F
used, or the engine log's request lines if it has them): describes per
hour, the fraction filtered as non-event, the Tier A seconds they hold
(prefill + decode per describe from the engine's own timing), and how
many of Ryan's turns began while a describe was in flight (results 54's
hold and abort should make this zero; read the `sev_aborted` rows and the
first-audio cost on those turns against results 75's +814 ms for the
gist).

A.2. What the non-event describes cost that anyone notices: TTFT on
Ryan's first request when a describe finished inside the previous
second, against turns with a quiet engine, from the per-call rows with
the `_count` deltas.

## Part B: the levers, each with its cost to SEV's purpose

B.1. Read `sev.py`'s trigger chain (the motion gate, `LOWFIRE`, the
cooldown, `filtered_non_event`'s own predicate): why 76 percent of
describes find nothing, and whether a cheaper pre-filter (a frame diff
threshold, the roster's change, the gist's own cadence) would decline
them before the engine is asked. State what each lever would have missed
on the day's events (the 120 that were events), by replaying the day's
triggers against the candidate predicate offline.

B.2. The ledger row: SEV writes a `perception.sev` row per describe
(event or not) with the result class, the engine seconds and the prompt
and completion tokens, chars only, so the instrument everyone queries
sees the caller; or the calls go through the gateway with a consumer tag.
Say which, with the cost.

## Part C: the bench-quiet predicate

C.1. A quiet engine cannot be read from the four-clause gate (it read
open through 7.7 a minute). For benches on Tier A (task 104's, any
later one) the gate gains a clause or the bench a precondition: SEV
paused for the arm by its own knob (name it; if none exists, one is
added behind a default of on), or a motion/presence predicate read from
`room_now`, with the restart's quiet rule unchanged.

## A, B and C.1 answered (2026-09-25 06:31Z, results 106 at 45139cbd); Parts D and E ruled

THE COST, from the engine's histograms: 3.172 s a describe (prefill 1.700,
decode 1.473, queue 0); all describes 22.4 percent of the engine's day,
the non-events alone 16.1 percent; SEV's prefill ~0 percent cached; a
non-event costs what an event costs (30.3 against 36.6 generation
tokens), so there is no cheap-failure path. WHAT RYAN NOTICES: a turn
whose REQUEST lands inside a describe pays +1,230 ms TTFT (n 25 p50
2,014 against n 280 p50 784; CI +935 to +1,770; p 3.35e-05; +1,310
band-matched on uncached tokens), a FLOOR because the control arm is
contaminated by the invisible 76 percent. "Turns in flight should be
zero" conflated two questions: onset inside a describe IS what the abort
handles and costs nothing measurable (underpowered below ~1.4 s, MDE
1,402); the costly variant is the request inside a describe, 25 of 457
visible and all 25 EVENT describes because a filtered one leaves no row,
so about one turn in four began inside a describe and the ledger saw one
in twenty. Exposure fell to 2.9 percent since the abort shipped, and all
eight remaining started their describe 0.5 to 2.9 s BEFORE the request:
SEV fires into the STT-finalisation gap, where `_onset_read` says he
stopped and `_speech_busy` says no run yet; the abort cannot win that
race. THE REPLAY SAYS NO cheap pre-filter: the only zero-miss lever saves
4.7 percent; roster-change costs 125 to 168 events; gist cadence saves
83.5 percent and misses 886 (68 percent); cooldown 6 to 25 s saves 67.6
and misses 616; the gate's own motion number is written nowhere and the
one motion column sits below the gate's threshold on 58 percent of real
events. WHY 76 PERCENT FIND NOTHING CANNOT BE SAID: `FILTER_NON_EVENT` is
returned from TWO conditions, `sev.py:1078` (no EVENT line) and `:1081`
(the model said none), labelled identically, `form = lines` on 6,240 of
6,240 rows; which one decides whether the fix is the PROMPT or the
TRIGGER. Flat at 65 to 80 percent every day since 09-19. B.2: the row,
not the gateway (no gateway route exists; a brain endpoint would carry a
290 KB mean mp4 at up to 10/min through the loop that serves his voice
and couple the eyes to brain restarts; SEV described straight through
the 05:59:37Z restart); row cost +1.82 MB a day. C.1: `PERCEPTION_SEV`
exists and is a start-time switch (default on, absent from the live
environ), not a pause; a perception restart resets every SEV counter;
a bench today brackets with `vllm:num_requests_running` and two
`tick_summary` rows; a `room_now` presence predicate alone is not
sufficient. Results 100 F corrected five ways (86.7 percent not 95;
4.14x / 7.50x not 4.7x; ~20.3 min not ~25; idle bimodal, 83 percent of
empty-room minutes at exactly 0); CLAUDE.md's bullet corrected here.
Three unacted: `SevCounters.call_ms` an unbounded list; `filtered`
excludes non_event so described = events + filtered + non_event;
`sev_dropped` rows stop at 2026-09-24T04:34:51Z.

RULED. Part D (gx10-1, in a worktree, one perception publish): the
per-describe `perception.sev` row for EVERY describe with the field that
does not exist today, `non_event_reason` in {`no_event_line`,
`model_none`} from the two sites, plus result class, engine seconds,
prompt and completion tokens, chars only; `call_ms` bounded like its
siblings; `described` reconciled in the row; and a RUNTIME PAUSE for SEV
(a flag the process re-reads, or a signal), so a bench can quiet the
engine without a restart that resets the counters; `sev_dropped`'s
silence since 09-24 explained or the writer fixed. Landed at an announced
perception restart (the robot's eyes, not its voice; counters reset,
noted). After one day of rows the split says PROMPT or TRIGGER, and that
is the next brief, not before. Part E (gx10-1, read then design, brain
side): the STT-finalisation hole. The ambient hold that covers the gap
between `_onset_read` saying he stopped and a run existing, obtainable
without the gateway route as the read says: name the state SEV would
read, where it is set and cleared, its cost if a hold is left set (a
declined turn must clear it), and the expected exposure after (the 8 of
8 remaining were in that gap). Design first, into results 106; the build
waits on the design's read here. The +1,230 ms floor is the number that
justifies both.

## Ryan's ruling (2026-09-25 06:40Z), verbatim

"I don't think anything can avoid this cost if we want to capture SEV
events, just mitigate for it when speech is detected if it will
interfere with an exchange."

So: the describe's engine cost is ACCEPTED as the price of seeing events;
no pre-filter, cooldown or cadence lever is pursued to reduce it (B.1's
replay result stands as the reason, and the question is closed). Part E
is the task: the hold that keeps a describe from interfering with an
exchange once speech is detected, covering the onset-to-run gap the abort
cannot see, with the abort as it stands for the rest. Part D's row and
runtime pause stay (visibility and the bench's quiet), but the
prompt-or-trigger question it would answer is now about SEV's OWN quality
(why the model finds nothing), not about saving engine time, and is
briefed on that footing if at all.

## Part E designed; its premise refuted; RULED not built (2026-09-25 07:44Z, results 106 E.0 to E.9 at ad0a6320)

THE PREMISE WAS WRONG, both halves: the onset state is set at the first
voiced frame and cleared only at the bound run's terminal (or the 30 s
ceiling), so the busy window SPANS the STT-finalisation gap by
construction (`speech_onset.py:272-296, 336-353, 426-435`); and all eight
remaining collisions are PRESENCE WAKES (`gate='gates:not-voice'`,
`admission_priority=30`, user turn `source IS NULL`, seven within 1.8 to
10.9 s of a person.enter/reappear row), the robot speaking first because
somebody arrived; Ryan had not spoken. A.1.4(ii) and A.2 pooled two
admission classes a column separates (320 voice at priority 100; 64
not-voice). Since the abort shipped, 0 of 217 of Ryan's voice turns began
inside a visible describe. Split by class the +1,230 ms is +1,238 on
voice turns (exposure already zero) and +338 on presence wakes (z 0.13,
CI -15,097 to +7,124, MDE 3,501 ms at n 13 vs 35): consistent with no
cost. The design that remains is a hold inside the perception process
(RoomStage already holds the SevStage object) from the `wake` row to the
turn's request or a 12 s deadline, removing about 7 of the 8 collisions
on a class where the cost has never been seen, at the price of declining
the describe that would have said a person walked in.

RULED: Ryan's instruction ("mitigate for it when speech is detected if it
will interfere with an exchange") is ALREADY MET by the abort: 0 of 217
voice turns exposed. Part E's hold is NOT built: it protects the robot's
own presence wakes, not an exchange, its latency cost is unmeasured and
consistent with zero, and its price is the arrival it would not describe.
Recorded as designed and declined, with the arithmetic; reopened only if
the presence-wake collision is ever measured to cost something Ryan
notices. Part D (the row, the pause) stays, held red on the cv2 receipt
as gx10-1 reports and rightly not skipped past. Two denominators for the
exposure (8/279 in A.2, 8/261 in E) are reconciled to ONE, named, before
either is quoted onward; until then neither is.

## Part D green and landed; the perception publish RULED NOW (2026-09-25 08:21Z)

6,246 passed on the live tree. The cv2 failures fixed by option 1 (the
tests no longer reach the overlay) and the guard made stronger: the gate
replaced by a context manager yielding a call log, so the paused arm
asserts the gate was never called; a new mutant (the pause check moved
after the gate) fails with "a paused tick scored the gate", which the old
assertion could not see. gx10-1's earlier diagnosis (the sparse cone) was
wrong: the agent ran the WHOLE suite under the overlay, both sides of its
baseline included, so the diff agreed with itself about the wrong
environment; the rule goes to CLAUDE.md. The code is in the tree
perception.service runs from under Restart=on-failure and perception has
not restarted (NRestarts 0 since 09-24T08:24:30Z). RULED: take the
announced perception publish NOW rather than leave it to a crash: Ryan is
asleep, the counters reset is accepted and named in the step line with
the last values before the stop, the eyes blind for the restart's
length (named), the gallery and persons bookkeeping rebuilt; the step
line names the commit, the new pid, and the first `perception.sev` row
with `non_event_reason` when it writes; the runtime pause driven once
(pause, a motion tick, no describe, unpause) and read in the same
window.

## Part D PUBLISHED (2026-09-25 08:25Z, gx10-1): perception restart 08:22:31.497Z

Commit 6e666bcb, 6,246 green, wrapper 3223310 / child 3223331. Blind
about 8 s (systemd's 0.324 s is not the eyes; rows again within ~10 s,
first describe 08:22:39.520Z). Counters reset, captured first from the
08:21:49.613Z tick_summary after 25 h: described 6,016, filtered_non_event
4,313 (71.7 percent), events 1,446, emitted 1,196, fires_motion 5,764,
fires_lowmotion 444, skipped_cooldown 215,905, skipped_stale 269,491,
ticks 1,176,280, sev_aborted 13, clips_dropped 13, rows_lost 0,
calls_failed 0. THE FIRST `sev_call` ROW (08:22:39.594Z) carries
`non_event_reason = model_none` (the model said nothing changed; the
TRIGGER side, not the prompt), result_class non_event, gate_motion 0.0
(the number written nowhere before) against motion 3.767, trigger
lowmotion, 1,778 prompt / 36 completion tokens, call_ms 3,156.957 (on
results 106's 3.172 s). One row is not a distribution. THE RUNTIME PAUSE
DRIVEN LIVE: sev_paused 08:23:10.810Z (file /run/user/1000/hexapod/
sev-pause), 40 s with sev_call rows 4 to 4, sev_resumed 08:23:51.095Z, a
describe after; one row per edge, no counter reset. DEFECT FOUND BY THE
DRIVE: the caller's `why` and `for_s` do not land on the `sev_paused` row
(it records the module's own rationale and for_s None), so a bench cannot
label its own window; not urgent, the pause is correct; fixed when the
file is next open, with a test that the row carries the caller's values.
After a day of rows the `non_event_reason` split is read and the
prompt-or-trigger question is briefed on SEV's own quality, per Ryan's
ruling.

## D.6, the first `non_event_reason` read (2026-09-25 12:46Z, gx10-1, results 106 D.6)

n 31 calls since the 08:22:31Z publish, ALL inside one 11.7-minute occupied
window (08:22:39 to 08:34:21Z; `person.leave` 08:34:33Z, no arrival since,
no describe in the four hours to 12:42Z, which is the low-motion trigger's
presence gate working, checked against perception alive, SEV not paused,
and the bound filter). Split: `model_none` 23, `no_event_line` 0 (never
written; the constant is reachable at sev.py:1397 and :1922 notes
truncation lands there, so NOT YET OBSERVED, not unreachable; it needs a
window with a truncating reply). Crosstab: lowmotion/non_event/model_none
22, motion/event 6, lowmotion/event 1, motion/camera_narration 1,
motion/non_event/model_none 1; so 22 of 23 low-motion fires found nothing
and 7 of 8 motion fires found something, NOT the exact pairing the
marginals (23/23, 8/8) suggested; gx10-1 caught its own near-send.
`gate_motion` separates the triggers with no overlap at the 8.0
threshold (lowmotion <= 4.819, motion >= 8.187). B.1's question (why
low-motion fires find nothing) untouched at this n. The split's first
reading says the trigger side, on one window.

D.6.1 (2026-09-25 14:43Z, 8572ba15): the sentence "silence with an empty room is
the designed behaviour" was too broad: the presence gate
(`_lowfire_allowed`, sev.py:2595-2604) is reached only by the LOW-MOTION
trigger; a motion trigger above the 8.0 threshold fires whatever presence
says, and two did at 14:37:39 and 14:41:02Z with the room empty since
08:34:33Z (gate_motion 8.17 and 9.841, both model_none). The number was
right and the prose generalised past a column already printed (the
prose-qualifier fault, gx10-1's third of the shape today). Running: n 33,
model_none 25, no_event_line 0. Flagged, not chased: above-threshold
motion in an empty room (ego-motion or a light change are the guesses).

## D.6.2 (2026-09-26 01:53Z, gx10-1): the day's split, and an engine-hour on an empty room

n 1,932 since the 08:22:31Z publish: model_none 1,782 (non_event), event
121, camera_narration 29; motion 1,909 (1,760 non-event), lowmotion 23;
non-event rate 93.4 percent. `no_event_line` 0 of 1,933, now a negative
with power (rule of three: under ~0.16 percent); still reachable in source,
so "not yet observed", and the truncation path is rare rather than
unmeasured. NOT one occupied stretch: Ryan's 9 voice turns were 16:40 to
16:48Z, the last person.leave 18:23:33Z and nothing since, and AFTER the
room emptied 1,286 describes over 7.47 h, 1,264 finding nothing, at 2.78 s
of engine each: 3,570 s, an ENGINE-HOUR of Tier A concluding 1,264 times
that nothing changed in an empty room. It is the MOTION trigger (1,909 of
1,932) firing above its 8.0 threshold with nobody there; the low-motion
trigger's presence gate protects the path that was already cheap. Ryan's
ruling (the cost is accepted; mitigate when speech is detected) was about
interference with an exchange; an empty room at 20:00 is a different
question, put to him as E.9 in task 111. Two unmeasured candidates: gate
the motion trigger on presence as the low-motion one is (cheap; loses
genuine empty-room events, a parcel, the cat); or raise the motion
threshold when presence is absent (keeps the capability; needs the
threshold measured). RULED the read that informs it: the `gate_motion`
distribution on the 1,909 empty-room motion rows against the occupied
ones, and what the 22 empty-room EVENTS were by class (chars and labels,
never text), so Ryan decides with numbers.

## Record

`docs/results/106-sev-describe-cost-and-visibility.md`; CLAUDE.md's
quiet-gate bullet already corrected (task 100 Part F); the SEV cost into
`docs/rules/turn-latency-invariants.md`.
