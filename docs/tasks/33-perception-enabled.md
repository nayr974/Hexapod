# Task 33: perception enabled, the Pi on the new gaze feed, the console sees the room (Phase 4, slice 3)

For `gx10-1`, with one robot-side config change that is Ryan's or the
deploy path's. Ryan's word on 2026-09-12 (20:40Z): "beside
re-measurement, let's continue with the phase." Phase 4's list in
section 7: ingest, faces, tracker, persons, room model, objects, gaze,
render, wakes, the console's perception views, and a gate of presence
and wake on recorded sequences, gaze round trip against the Pi's local
loop, tick p50 under 97 ms. After tasks 31 and 32 what is built and
measured: everything but gaze (the Pi still runs its own tracker and
pulls nobody's feed), the console views, and the enable itself. This
slice does those three and closes the gates it can.

## Part A: the unit enabled

1. Part E's gates from task 31, in order, each recorded before the
   next: (a) the deployed tick's `tick_started` row names its seven
   stages and the runtime (it does, results 31 C.1; cite the row);
   (b) the render never instructs the question and names known people
   (task 32 C.2, live at 19:15Z; cite); (c) a perception restart with
   Ryan present produces no second greeting (the persisted ledger,
   task 32 A.2): stop and start the tick with him in frame, wakes
   armed, and read the rows for two minutes; once, on my cue; (d) the
   dark-camera self-heal is armed by the unit's env file, not by a
   manual launch (results 31 noted `restart_armed: false` on every
   manual start; the unit's env sets it).
2. Then `systemctl --user enable --now perception` on gx10-1 with the
   env file as `deploy/perception.env.example` documents (store sink
   on, wakes remain the brain's flag), `After=brain.service`, and the
   launch line exactly the unit's (results 31 recorded a shorter line
   silently dropping to CPU). `/health` or the console shows the tick's
   state, stages, runtime, camera health and last frame sequence.
3. Then leave it running and take the first day's numbers the next
   morning: tick p50 and p95 over the day, camera faults and self-heal
   events with times, wakes delivered and what the robot said, objects
   written per hour, the gist's Tier B cadence and what it cost speech
   (the cell results 31 Part D said was a later number: task 19 Part
   B's instrument on `bench19-speak` with the gist firing, three runs).

## Part B: the Pi on the new gaze feed

1. The Pi pulls `faces.json` at 4 Hz from a URL in its config
   (`FACE_WIDE_*`, rules 12) and hints its own tracker with the face.
   Task 31 B.5 serves the same document from the console API, bearer
   gated, fifteen times fresher than the old service's claim. Pointing
   the Pi at it is a config change on the robot: write the exact change
   (the URL, the bearer token's source, the restart of the app through
   the daemon's route) as a numbered procedure in the results, and
   either Ryan runs it or, if the deploy path (`make robot-deploy`)
   carries the Pi's config, gx10-1 runs it under his standing word,
   announced, with the old value recorded for the way back.
2. Measure the gate: gaze round trip against the Pi's local loop. With
   the feed consumed, the Pi's tracker takes the hint; record from the
   Pi's journal (read-only) the hint rate and staleness it reports, and
   from gx10-1 the feed's freshness at the Pi's poll; compare with
   rules 12's local loop (inference 12 to 15 Hz, locked ROI about 17
   ms) and state whether the feed is better, equal, or worse than the
   Pi alone for keeping a face centred, by the Pi's own `attention`
   telemetry if it has any and by a recorded sequence of the head
   following Ryan otherwise. The plan's fallback (6.3) stands: if
   worse, the Pi keeps its own tracker and the feed stays for the DoA
   and mouth binders that also read it.
3. The pushed `gaze` frame and the head hold (the proposal) remain
   Phase 5's; say so.
4. Deferral (2026-09-12 22:10Z): Ryan delegated the Pi change to the
   planning session's discretion ("You can make the Pi change at your
   discretion, I'm not needed"), and it is deferred: the Pi derives the
   object-bearing and refresh-target routes from the same URL (rules
   12's reverse channel) and the console serves neither, so switching
   now would silence `[LOOK:<object>]` and the idle glance. The switch
   happens in the next slice after those two routes exist on the
   console API from perception's room model, by the procedure written
   here, announced, with the way back first.

## Part C: the console sees the room

1. Perception views on the console, read-only over the store, in the
   console's own style (task 13, task 23): the room now (people with
   names or "not yet introduced", attention, last seen, bearing;
   objects with bearings; camera health with dark and frozen counts
   and the last self-heal); a person page (prototypes banked, enrolled
   by, first and last seen, wakes delivered); the camera's last frame
   as a thumbnail no larger than the faces feed's frame size, bearer
   gated like everything else; and the perception fault line (dark,
   frozen, transport) over the last day. Routes added to
   `docs/contracts/console-api.md` with the OpenAPI test, task 23's
   precedent.
2. Tests: each page renders on an empty store and on a fixture store
   carrying task 32's enrolment and task 31's objects.

## Part D: the binder's blocker, read

`turns.speaker` is NULL on every voice turn (results 32), so the
speaker binder has never bound. Read-only: where the Pi would set a
speaker or diarizer tag on the voice protocol (`voice-protocol-v1.md`,
the Pi's `audio_subprocess` diarization path in RRRobot, and the STT
service's diarization output on gx10-2 if any), and what the gateway
does with it. Report whether the tag exists and is dropped, exists and
is never sent, or does not exist; the fix is the next brief's, Pi-side
or gateway-side as the read says.

## Part E: the measurement debt, last

1. Results 32's offline gate: D re-measured at 21 repeats under the
   current prompt; fixture A's assertion ("route 2 never confirms")
   rewritten to the shipped design with the reasoning; B's `anon` miss
   kept as a finding.
2. Task 31 C.3's person sequences when Ryan chooses how the head is
   held (his three options stand; the recorder and replayer are
   built).

## Out of scope

Gaze as a pushed frame and the head hold (Phase 5), enrolment views
beyond the person page (Phase 7), any behaviour rule (deferred by
Ryan), the gx10-2 arm (optional, on the route scripts).

## Rules

Everything in CLAUDE.md and tasks 31 and 32's rules. The unit is
enabled only after Part A's four gates are recorded; the Pi's config
is changed only by Ryan or the deploy path, announced, with the way
back written first; the brain restarted by its unit only, announced;
wakes armed are the brain's flag and stay as Ryan left them; results
`docs/results/33-perception-enabled.md`, raw under `bench/33/`.
