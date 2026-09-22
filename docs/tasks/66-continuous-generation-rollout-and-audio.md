# Task 66: qualify continuous generation, reversible rollout, audio-gap measurement

Ryan explicitly approved all three steps on 2026-09-22: verify interruption,
tools and speech delivery; if they pass make a reversible configuration change;
then measure actual speech gaps automatically. Preserve model, precision, full
context/history and all unrelated behavior. MTP remains out of scope. Use Sol
medium, existing workers, no new agents. Windows reviews one qualification
handoff; GX1 owns integration and rollout, GX2 its own TTS service/telemetry.
Results `docs/results/66-continuous-generation-rollout-and-audio.md`, artifacts
under `bench/66/<own-box>/`. Use canonical Task65 results at46c57a26, not the
older unpublished RoomBlue alternative on GX2. Preserve that unrelated work.

## Phase 1: reconcile and qualify privately

GX1 reads current engine/brain health and effective decode pacing from the
running process, not the example env file. Allowlist individual nonsecret env
keys and parse env files without executing or printing secrets. If continuous
generation is already live, record a no-op deployment and test that actual mode;
do not switch away merely to manufacture a rollout. Record exact source, image,
model revision, block, argv, unit settings, configuration value and timestamp.

GX2 prepares a bounded private harness over the actual production voice gateway,
RunEngine, tool loop, clause cutter, TTS client and PCM framing/parser. Reuse
Task65 and existing voice tests. No substitute speech/pacing algorithm. Register
a synthetic session with its own Store/onset/runtime and in-memory tool stubs;
never use Ryan's session or start Brain's whole lifespan. Exercise real paths:
short completion, long multi-clause streaming, cancellation during generation,
during TTS and during playback, tool preamble/result, and final delivery after
the last audio. Mock tools never perform external actions. Check ordered,
nonduplicated text/audio, correct terminal state, no orphan tasks/streams, no
audio after cancellation, truthful preambles and retained context facts. Use
fixture-provenance facts (locker23 and ownerMira), not the invalid badge oracle.

Run one complete offline entry including failure/timeout cleanup and actual
supervisor dry run. Tests must see their assertions fail on deliberately invalid
sequences. Keep engine production source unchanged unless a concrete defect
requires a separately reviewed fix; don't expand scope into a new framework.
Preparation:30minutes, at most two focused correction cycles, existing venv,
512MiB limit/single-thread BLAS, no broad full suite. Report a precise missing
seam if the real voice path cannot be isolated within that bound.

## Phase 2: bounded actual TTS comparison and rollout gate

Only after Windows reviews the package and announces a concrete window, GX1
drives fixed private model conversations through the actual production TTS path
to GX2's existing service. GX2 records its own timestamped load/service identity;
neither worker changes the other box. Coordinate request start stamps through
Windows. Keep normal ambient load out of comparison using the reviewed bounded
producer hold and independent restoration. No engine, TTS or TierB restart.

Use three fixed profiles (short, multi-clause, mocked tool result), two balanced
pairs each: current/previous hold mode versus continuous, same full fixture,
decoding/output budgets, TTS voice/settings and cache preparation. Freeze exact
request bodies, facts/quality oracle, pair eligibility and cache checks before
live calls. Retain failures/exclusions; no retry-to-success. Require request1
and continuation witnesses in hold multi arms, otherwise no comparison of that
path. Actual TTS is authorized; Pi speech/motion and room microphone recording
are not required or authorized by this brief.

Consume real generated PCM through the production playback parser and a private
sample-clock sink, at the actual sample rate. This measures audio availability
and buffer underruns without the robot speaking. Record first playable audio,
PCM sample counts/durations, arrivals, queue depth, boundary underrun duration,
largest and total unintended gaps, complete playback time and cancellation
cutoff. Distinguish intended silence inside PCM from starvation between chunks.
Save synthetic audio only and inspect rendered outputs for truncation/duplication.
Observe one positive continuity control and an injected delayed chunk that must
produce a measured gap. Do not call network arrival gaps audible gaps. A software
playback sink does not establish physical speaker acoustics; state that limit.

Freeze a single live schedule within120generationPOSTs,32tokenizerPOSTs,
80TTSPOSTs and15measuredminutes, whole-request deadlines60s. Count preparation,
cancelled, tool-loop and failed requests before dispatch. At most one foreground
and one background generation; no load flood. Stop on engine/transport errors,
production activity, boot change or existing memory guard. Useful conversation
quality, tools and interruption must all pass; reject improved timing bought
with missing context, clipped speech, failed cancellation or new long gaps.

If qualification passes and measured speech delivery is non-regressing, GX1 may
set only BRAIN_DECODE_PACING=off through the existing operator configuration.
Preserve and record the exact previous setting as the rollback. Don't change
defaults or unrelated knobs. Restart the brain only on exact tested clean HEAD,
clean brain/tests including untracked, writers stopped, installed unit no-op or
install plus effective readback, and same-call quiet/health gates. Engine unchanged.
Read effective pacing after restart, model health and voice reconnect. Drive a
small predeclared private post-change verification using the same actual audio
instrument within the aggregate budget. If post-change guards fail, restore the
previous configuration with the same clean-tree and quiet gates. Record no-op
explicitly if off was already live. No further user permission is needed for
this specifically approved, gated reversible change.

## Safety, handoffs and publication

Critical live work and restoration run in the reviewed independent systemd user
SERVICE/cgroup, direct interpreter, bounded memory/time, per-second local health
trace, child termination/reaping and independent ExecStopPost restoring all
original producers. Never put boot, restoration or restart policy in a harness
watcher. No engine recovery is part of this task. Abort at available<4GiB OR
(free<2.5GiB ANDavailable<11GiB), retain existing watchdog thresholds.

Each worker owns its box only. No dockerexec, bulk NVMe writes/downloads,
dependency/system/security/driver/power changes, model/cache deletion,
third-party clone edits, secret output, pattern process control or private
captures in Git. Exact files from images only after size check into tmpfs.
Tmpfs for sizeable scratch, small text/public evidence in bench, no file>5MiB;
record scratch du at closeout. Units stopped through units, processes by knownPID.
Serialize publication through Windows; standing Hexapod sync/commit/push
authorization reaffirmed by Ryan. Explicit intended paths/staged diff, safeFF,
no reset/restack/stash/forcepush/branch/PR. Preserve incoming newer results.

Send one READY/BLOCKED handoff with code/hash/commands and positive/negative
receipts to Windows task01a0c773-ad6d-7c13-a4f1-364737bd3783 hostlocal. After live
work report measured paired deltas, quality/exclusion queries, audio limitations,
configuration before/after/rollback, final services/engine state and source hashes.
No chat-only result and no mock speed claim. Work autonomously within these
bounds; completion messages replace per-step direction. Stop after the three
approved steps, with no MTP work or speculative additional experiments.
