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

## Part A closed (2026-09-25 05:38Z, gx10-2, results 107 at 2dfc03e8); Part C added

DRIVEN: one SIGTERM to MainPID 788157 at 05:36:28.944Z; /health 000 at
28.977; systemd scheduled the restart at :34 (counter 1) and started at
:36; /health 200 at 36.622Z. 7.6 s, no hand, RestartSec 5 + ~2.5 s start,
against 22 s and NRestarts 0 before. A.1: Restart=always, RestartSec 15 s
-> 5 s to match Tier B, reason in the header; `systemctl --user stop` is
still honoured. A.2: ExecStartPost polls /health on
`${HEXAPOD_BIND_ADDR}:18801`, BOUNDED at 120 s inside the 12 min
TimeoutStartSec (a departure from Tier B's unbounded `until`, ACCEPTED:
a bounded poll that fails the start is the better shape and Tier B's is
the one to bring into line), in the idiom the unit already used for its
TTS ExecStartPre at :355. The gap: before, active 05:28:24Z and /health
200 at :32 (8 s active-but-deaf); after, ActiveEnterTimestamp
05:35:56.000Z against first 200 at 56.059Z, with `systemctl restart` not
returning until health answered; the two are a cold start and a warm one
and are not a like-for-like timing, and the property bought is a zero
window BY CONSTRUCTION, not a smaller number. Publish mute 2.5 s against
the ~10 s announced. Route: the symlinked unit edited in place,
`systemd-analyze --user verify` clean, daemon-reload, values read back
from `systemctl show`. Owed: gx10-1's confirmation of STT over the link.

## Part C: the same two edits on `tts-qwen3-vc.service` (gx10-2, now)

gx10-2's finding: the three speech units still disagree, and TTS carries
the identical defect in both halves (Restart=on-failure, RestartSec 15 s,
no readiness barrier), so a SIGTERM to the TTS engine today leaves the
robot mute with no automatic recovery, and its `active` is not serving.

C.1. Restart=always, RestartSec 5 s, the reason in the header; the
`Requires=`/`After=` on Tier B's successor unit unchanged.

C.2. A bounded ExecStartPost polling the exact URL the brain probes for
TTS readiness (name it from the brain's voice gateway source, not from
memory) on the bound address, in this unit's own idiom, with the bound
chosen from the unit's measured start (the TTS load is longer than STT's;
read its last three starts from the journal before choosing).

C.3. The same publish shape as Part A: step line with the expected mute
(the TTS start time from the journal, not a guess), symlink edit,
verify, daemon-reload, restart, values from `systemctl show`, the
readiness URL 200, then ONE SIGTERM to MainPID with the recovery timed
from the journal, in the same announced window. gx10-1 confirms TTS over
the link after. The three-unit table in the results, agreeing, or naming
what still differs and why (Tier B's unbounded `until` is the candidate:
if it is brought to a bound, it is its own one-line commit with its
reason, or left with the reason it stays).

## Part C closed (2026-09-25 05:45Z, gx10-2, results 107 at 29224df6; Tier B's bound fbc5c7e2)

MY BOUND METHOD WAS WRONG FOR THIS UNIT: the journal's last starts (108,
100, 95, 0, 0 s) measure the ExecStartPre chain, chiefly the Tier B
barrier at :332 (long when Tier B was still coming up, zero when it was
serving), because with no ExecStartPost `Started` fires when `docker run`
is spawned; none is the container's time to /health. The bound came from
the budget (Tier B barrier up to 600 s inside TimeoutStartSec 780, so 120
s), and the publish measured the container at 44.2 s to /health, not the
34 s the STT unit's header documents: THE DOCUMENTED 34 s IS OPTIMISTIC
by 10 s. URL from source: console/health.py:85 maps tts to /health; the
address is BRAIN_VOICE_TTS_URL's (gateway_voice/config.py:136,197), the
bound one; /health unauthenticated on both bindings, so no key near the
unit line. DRIVE: one SIGTERM to MainPID 790260; mute 05:41:52.728Z to
05:42:42.554Z, restart scheduled at :59, NRestarts 1: 49.8 s, no hand,
which is RestartSec 5 + ~44 s container start. Stated plainly: the
container is the cost, not the policy; automatic recovery means about
fifty seconds mute, better than mute until noticed and not fast; if that
matters it is a container-start question, not this unit's. Tier B's
`until` bounded (300 x 2 s = 600 s inside 900; about 2.2x the swap's 4.5
min) in its own commit with the reason (an unbounded poll cannot fail a
start and surfaces a generic timeout instead of its own message); Tier B
NOT restarted, file and daemon-reload only, the bound applies at its next
start. The three units agree: always / 5 s / a readiness poll on the
bound address; two named differences (Tier B probes /v1/models with 401
as up; 600 s because its start is minutes). Owed: gx10-1's link reads
for STT and TTS. Task 107 CLOSED.

## Hazards

The live STT's key file and argv untouched; the bind address unchanged;
the outage announced at the step line and taken, not held; the 1 Hz
record beside it; the way back is the previous unit file from git, with
`daemon-reload` and a restart.

## Record

`docs/results/107-stt-unit-restart-and-readiness.md`; the unit's settings
as `systemctl --user show` reads them; the SIGTERM drive's journal lines.
