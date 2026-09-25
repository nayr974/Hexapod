# Task 107: the STT unit's restart and readiness (gx10-2)

Box: **gx10-2**. Written 2026-09-25 by the planning session from results 103's
incident (05:28:10Z, 22 s deaf). Runs now; a publish on the speech box
taken at the step line under the standing order.

## Why

Results 103: a SIGTERM to the live transcriber left the robot deaf with
`stt-nemo-speech.service` at `Restart=on-failure` (`deploy/gx10-2/
stt-nemo-speech.service:426`) and NRestarts 0, because a clean exit is
not a failure; it came back only because a hand started it 14 s later.
And the unit reads `active` about 8 s before `/health` answers, having no
readiness barrier, so any consumer or gate that reads `active` reads a
transcriber that is not yet serving. Tier B's successor unit already has
both properties (task 102 A.1).

## Part A: the two edits, one commit, one restart

A.1. `Restart=always` with `RestartSec=` stated, and the reason in the
unit header: a transcriber is stopped through its unit, never by signal,
and a signal from anything else is an outage to recover from, not a stop
to honour. Read against the TTS unit's and Tier B's settings so the three
speech units agree, and say if they do not.

A.2. An `ExecStartPost` that polls `/health` (the exact URL the brain
probes, on the address the unit binds) until 200 or `TimeoutStartSec`,
in the shape Tier B's unit uses, so `active` means serving. The 8 s gap
measured before and after (the unit's `ActiveEnterTimestamp` against the
first `/health` 200 from a 1 Hz probe).

A.3. The publish: `git status` clean, the step line naming the commit and
the expected mute (one STT restart, about 10 s), the linked-unit route
(`daemon-reload` after the file changes on disk, since the installed unit
is a symlink into `deploy/gx10-2/`; never `make units-install`), the
restart, `systemctl --user show` for `Restart`, `RestartSec` and
`ExecStartPost` as installed, `/health` 200, and gx10-1 asked to confirm
STT answering over the link. Then the check that matters: a SIGTERM to
the running process BY ITS PID (from the unit's MainPID) with the
restart's timing read from the journal, once, in the same announced
window, so the policy is seen to fire before it is trusted.

## Part B: the rule, for CLAUDE.md (proposed, not written by the worker)

`pkill -x` is not the safe form of `pkill -f` on a box where a bench and
a live service share an executable, which is the normal case; and a line
that prints a sentence about what it did not do is worse than one that
prints nothing, because the transcript then defeats the review.

## Hazards

The live STT's key file and argv untouched; the bind address unchanged;
the outage announced at the step line and taken, not held; the 1 Hz
record beside it; the way back is the previous unit file from git, with
`daemon-reload` and a restart.

## Record

`docs/results/107-stt-unit-restart-and-readiness.md`; the unit's settings
as `systemctl --user show` reads them; the SIGTERM drive's journal lines.
