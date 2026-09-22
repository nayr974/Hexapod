# Task66 GX1 closeout

At 2026-09-22T21:42:31Z the engine remained stopped after the unchanged memory
watchdog's deliberate stop.  Brain and perception remained active and brain
health reported `ok`; effective pacing remained `first_clause_hold` with event
release, 2.0-second opening floor, 4.0-second cap and abort enabled.  This is a
retained working configuration, not a newly proven speed gain.

The final bounded offline supervisor qualification passed nine positive and
negative checks.  It rejects the earlier canned-text/simulated-hold seam,
enforces aggregate dispatch and request ceilings, preserves every operator-env
byte outside the one allowlisted pacing key, rolls an uncommitted pacing change
back through independent restoration, restores producers after watcher death,
and exercised the complete 600-s recovery-verification loop with fake adapters.
No engine, brain, TTS or environment change occurred during preparation.

The repository-required publication command was attempted once in independent
`hexapod-task66-gx1-tests.service` with a 2-GiB/1800-second ceiling.  It did not
run a suite: `make test` reported `No rule to make target 'test'`.  No alternate
or repair cycle was started after Ryan's stated final-test boundary.  The
focused nine-check supervisor qualification above is the test evidence for
these GX1-only files; whole-tree test coverage remains unavailable in this
closeout.

The recovery path is independent of the deferred comparative Task66 window. It
reuses the exact Task64 plan, image, container identities, argv, precision and
watchdog.  The service saves producer states, checks current source/health/
quiet/unit/listener/memory gates, stops producers, changes only the stopped
candidate's restart policy from `unless-stopped` to the actor's required `no`,
and invokes the qualified actor.  The actor restores and reads back
`unless-stopped` at readiness.  Both `finally` and `ExecStopPost` restore the
original producer states, with the previously qualified 300-second stop
timeout.

After readiness, recovery makes one private local completion and records no
response text. It verifies brain/voice/STT/TTS health and both head-link sockets,
then checks container identity, restart count, restart policy, memory and the
unchanged watchdog once a second for ten minutes, with repeated service and
link health probes. A failure is terminal for this recovery attempt; guards are
not weakened and the engine is not repeatedly booted.

`BRAIN_DECODE_PACING=off` is not selected.  The published GX2 result is an
offline synthetic-PCM qualification and explicitly does not establish live TTS
performance or physical acoustics.  The live comparative Task66 window and MTP
remain deferred.

Recovery was launched once at 2026-09-22T21:46:25Z from published commit
`b073e6f5`. systemd refused before `ExecStart` with `209/STDOUT`: the command
set the `/dev/shm` record pathname but had not created its directory before
systemd resolved `StandardOutput=append:<record>/service.log`. `ExecStopPost`
was refused for the same setup reason. The supervisor did not enter, producers
were never stopped, and the candidate was never started or changed. Readback
afterward was `brain=active`, `perception=active`, watchdog inactive, candidate
stopped with exit 0, OOM false, restart count 0 and policy `unless-stopped`.

Ryan's boundary made a recovery failure a concrete blocker with no repeated
boot. No second launch was attempted. The command in `README.md` now records
the missing `install -d -m 700 "$record"` prerequisite for a future reviewed
session, but that corrected launch is unexecuted. The robot is therefore not
claimed working: its brain, speech services and head link remain up, while its
Tier A model engine remains down.
