# Task 54: no describe in flight when Ryan speaks: the onset signal, the hold, and the abort

**Box:** gx10-1 (the brain's voice gateway and the perception SEV
stage). **Depends on:** results 52 Part D (stage 1; 6008f65), results
53 F.3 and the frame arithmetic (79e5720), results 49 Part D. **Results:**
`docs/results/54-no-describe-in-flight.md`, raw under `bench/54/gx10-1/`.
Written 2026-09-20 18:59Z on Ryan's words of 2026-09-20: "Let's park it then, and
pursue the 'not having a describe in flight when you speak' approach
first. If that's not sufficient, we can explore 4 frames. I'm far less
interested in a Tier B approach."

## Goal

A voice turn that arrives while a clip describe is in flight waits for
the describe's prefill step to end (results 53 F.3: probe first token
in the describe's first output batch on 11 of 12 rows; 1,767 ms median
and 2,540 ms worst against 512 ms clear air; every row over Ryan's
one-second bound). The scheduler will not preempt an in-flight prefill
for a priority-0 turn (results 49 Part D; results 53 F3-chunk), so the
only lever that removes the wait is not having the describe there: a
clip is not submitted once Ryan has begun to speak, and a describe
already running is aborted the moment he does. Today neither exists:
SEV's gate (`SpeechProbe.busy()`, two store queries over
`/run/user/1000/hexapod/store.sock`, 0.05 ms) reads a signal that is
2,638 ms p50 behind the first voiced frame, so it cannot fire for any
turn younger than 2.6 s and drops 10.2 percent of clips (results 52
Part D stage 1); the onset itself is born at `turn_end.py:381`, the
first statement of `_on_vad`, and is published nowhere; and SEV has no
abort at all (`conn` is a method local, results 52 Part D stage 4).

The residual, stated before the build so the read is honest: an abort
lands at the scheduler's step boundary, so a describe whose first
chunk (1,600 tokens plus the whole encode at 8 frames) is already
executing when the onset arrives still costs the turn that step; only
the second chunk and the decode are saved. What this task changes is
the frequency and the magnitude of collisions, not their possibility:
a clip arriving after the onset costs nothing, a describe in its first
chunk costs that chunk, and 4 frames (item for later: results 53's
frame arithmetic, 800 instead of 1,600 tokens) is the lever on the
chunk itself. The read in Part D says what share of Ryan's turns land
in each case.

## Part A: the read before the code

1. **The onset.** From the gateway's code, with file:line: the first
   voiced frame's arrival, the VAD's open decision and its threshold
   and minimum-speech settings (task 47's `VAD_THRESHOLD`,
   `VAD_MIN_SILENCE_S`, the speech-side equivalents), the `_on_vad`
   entry at `turn_end.py:381`, and the wall time between the first
   voiced frame and that entry on Ryan's own turns from existing rows
   if any carry both stamps (n and the query); if none do, say so and
   Part B's writer stamps both.
2. **The end.** What marks the moment after which a describe can
   safely resume: the turn's `final`, its `first_delta`, its first
   audio, or its run's FINAL (marks.py's `_CHAIN`, results 46), with
   the reasoning for which one Part B gates on. A describe submitted
   during the turn's own decode co-batches its first chunk with the
   turn's decode steps; results 52 Part D measured stages 4 and 5 at
   +155 ms, and that is the number the choice rests on; state it.
3. **SEV's path.** `_assemble` to `complete()` (results 50 Part A:
   `sev.py:1966-1977` treats a failed `complete()` as `calls_failed`
   plus a drop and continues); where the clip is built and where the
   POST leaves; what a cancellation of the POST does today (nothing:
   no abort); the `sev_dropped` and `sev_silent` counters and their
   writers.
4. **The engine's abort.** From results 52 Part D stage 4 and the
   image's own code: TCP disconnect → `with_cancellation` →
   `AsyncLLM.abort` → `finish_requests(FINISHED_ABORTED)` at the step
   boundary; `with_cancellation` arms only after the body is parsed
   (results 52 A.4), so an abort during the 0.09 s admission is not
   seen until after it; what the engine logs on an abort, so Part D can
   count them from the engine's side as well as SEV's.

## Part B: the build

1. **A speech-onset publisher in the gateway**, written at the first
   voiced frame that opens the VAD (not at `_on_vad`'s later entry if
   A.1 shows a gap), and a **voice-busy state** that stays set from the
   onset until the point A.2 chooses, then clears. One writer. The
   channel is zero-round-trip for the reader: a small file under
   `/run/user/1000/hexapod/` rewritten atomically (rename), or a
   `SOCK_DGRAM` broadcast, or the existing store socket if its 0.05 ms
   is judged enough; the choice is stated with the reason and the
   measured read cost. The state carries the onset stamp, the busy
   flag, and the writer's PID so a stale file from a dead process is
   detectable (a file older than N seconds with the PID gone reads as
   not busy, never as busy).
2. **SEV holds.** Before `complete()` is called, SEV reads the state;
   if busy, the clip is not sent, a `sev_held` row is written with the
   onset stamp and the clip's own stamp, and the clip is dropped (Ryan's
   rule: event loss is acceptable; no queueing of stale clips). The
   read is also taken at clip assembly, so a clip assembled during a
   turn is not encoded at all.
3. **SEV aborts.** While a `complete()` is in flight, SEV watches the
   onset (a second reader on the same channel, or the file's mtime at a
   short period, the mechanism stated with its latency) and on onset
   closes the connection, writes a `sev_aborted` row with the onset
   stamp, the POST's stamp and the elapsed time at abort, and counts it
   as a drop. The `conn` becomes something that can be closed from
   outside the call.
4. **Resume.** After the busy state clears, SEV resumes describing
   new clips; clips held or aborted are not resent.
5. **Counters and health.** `sev_held`, `sev_aborted`, the onset-to-
   read latency per event, and the busy state on perception's health;
   the brain's health carries the onset writer's last stamp.
6. **Config.** The end point of the busy state (A.2's choice) and the
   watch period as settings, defaults the values A.1 and A.2 justify;
   the whole behaviour switchable off.

## Part C: tests seen to fail

The sequence, not the predicates (CLAUDE.md): a fresh gateway process
with no turn yet reads not-busy; an onset with no run row yet reads
busy within the channel's latency; an onset arriving with a `complete()`
in flight aborts it and writes the row; an onset with no describe in
flight holds the next clip and writes the row; the busy state clearing
at the chosen end point and a clip after it being sent; a stale state
file from a dead PID reading not-busy; the switch off restoring
today's behaviour. Each assertion run once against input that must
fail it. The whole tree's tests before the publish, the count from a
real summary line, the brain's venv still importing `brain.app` with
CPU providers only.

## Part D: the publish and the read

1. Publish at the quiet gate as its own announced restart of the brain
   and perception units, `make units-install` or its no-op named, the
   tree read in the same call.
2. On Ryan's next hour of turns, from the ledger with the queries:
   onset-to-read latency at SEV (p50, p95, max, n); clips held and
   aborted with, for each abort, the elapsed time at abort against the
   describe's admission so the record says whether it was in its first
   chunk; the turn chain of results 46 on his turns with a describe
   held or aborted in the same window, against F.3's 1,767 / 2,540 ms
   and clear air's 512 ms; and the share of his turns that met each
   case (no describe near, a clip held, a describe aborted in its first
   chunk, a describe aborted later).
3. The collision arm re-run in F.3's shape with the behaviour on, at
   the gate, bench session, the Pi never spoken to: a voice-shaped
   probe fired 0.30 s into a describe, but with the onset written by
   the bench at the probe's send (the bench standing in for the
   gateway's writer), n=6, worst against worst against F.3's pixel arm
   and against the bound; and the same with the onset written 0.30 s
   BEFORE the describe's POST so the hold path is exercised (the
   describe never sent, the probe at clear air). The registered
   prediction, written in the harness before the run: the hold arm at
   clear air; the abort arm's worst case at about the first chunk's
   time, which is unmeasured and is what this arm prices.
4. Ryan's judgement, asked once: over the next day, does the robot's
   first word still stall when it has just seen something.

## Out of scope

Four-frame clips (Ryan's next lever if this is not sufficient; the
frame count is already configurable); V (parked; the grammar stays
live and unused, the tower stopped); Tier B; gaze; beeps.

## Rules

CLAUDE.md's, all, and these named: the onset writer and every reader
share their keys as constants; a guard is tested against the state
sequence that ordered it; the whole tree's tests before the publish;
the quiet gate is a quiet-session gate and every engine-side row
carries the counter deltas; a prose qualifier is not a check; one
line to the planning session per push. Clock: Part A committed by
2026-09-20 22:00Z or the blocker; B and C by 2026-09-21 02:00Z; D at
the gate after; the read as Ryan's turns arrive.
