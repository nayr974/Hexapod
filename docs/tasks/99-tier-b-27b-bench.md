# Task 99: Qwen3.8-27B NVFP4 as Tier B, benched as a stand-in (gx10-2)

Box: **gx10-2**. Written 2026-09-24 by the planning session from Ryan's
words: "The Qwen3.8 model is *excellent* in comparison, but a much
heavier load and I expect it would impact speech generation. I would
trust it for all visual analysis, but leaving the second box idle most
of the time seems wasteful." and "lets bench it, yes".

## Why

Tier B (`deploy/gx10-2/tier-b-vllm.service`: `Qwen/Qwen3.5-4B` at
`851bf6e8`, BF16, `--gpu-memory-utilization 0.20`, `--max-model-len
16384`, four images per prompt) serves eight consumers (the floor
classifier on the turn path, the one-sentence gist, `mind.intent`,
`mind.preoccupation`, `mind.predict`, `mind.loom`, `mind.reverie`,
`mind.replay` off; the plain camera look until 2026-09-24). Results 89
and 90 measured the 4B failing the mind consumers' bar before prompt
work and still short after it. `deploy/gx10-2/models.lock` lists
`unsloth/Qwen3.8-27B-NVFP4` at `57926bac` (13 files, `model.safetensors`
22,568,192,096 bytes) on this box. The question is whether it fits
beside speech, what each call costs on it, what it does to the speech
engine while it decodes, and whether it clears the bar the 4B fails.
Nothing live changes in this task; the swap is its own brief on these
numbers.

## Part A: fit

A.1. The checkpoint verified against `models.lock` by sha256 for every
file before it is loaded (a 22 GB hash: detached, its own log, a
scheduled read; never a harness background task). `config.json` read
for the architecture: whether it carries a vision tower (the family
does; if this checkpoint does not, "all visual analysis" is off the
table and Part D.3 is struck, said at once).

A.2. A stand-in vLLM on loopback, its own port, the same venv as the
live unit with the venv's bin first on `PATH` (results 89's ninja
finding), the live unit's argv as the base and every flag diffed
(NVFP4 on this engine and GPU needs its own quantisation flags; results
41's checkpoint failure is the precedent for a load that does not work
being a result, recorded with the exact error). `--gpu-memory-utilization`
chosen from the box's total and what STT, TTS and the live 4B already
hold (the unit file's own note at `:56`); the value and the arithmetic
in the results. Memory before, during and after the load; load time;
the 1 Hz record across the load (the spike's height and length are the
first cost); free room at the chosen utilisation stated as KV tokens.

## Part B: speed, per call type, paired against the 4B

B.1. On the stand-in, the production request shapes, built by the
consumers' own builders (task 89's driver for `mind.intent` and
`mind.preoccupation`; `gist.describe_messages` with the one-sentence
`GIST_SYSTEM` and `GIST_MAX_TOKENS`; `tools/camera.py`'s new detailed
`DESCRIBE_SYSTEM` at its 600 ceiling; the floor classifier's 24-token
shape from `turn/gates.py:215-222`): n = 20 each, one at a time,
TTFT, decode tokens per second, e2e, prompt and completion tokens,
finish reason; the `_count` deltas per request. The image calls use a
synthetic frame at the production size (640 px q85), not a frame of
Ryan's house; speed only, never quality, from that frame.

B.2. The same shapes against the LIVE 4B in the same window, one at a
time, n = 20 each, so the pair is on one box at one hour (the live unit
is the consumer's own endpoint; these are bench requests at priority 1,
and the speech hold applies to them as to any Tier B call). If the live
4B may not be driven that hour, a 4B stand-in in the same recipe, said
so.

B.3. The table: per shape, 4B against 27B, with the ratio.

## Part C: what speech pays while it decodes

C.1. Task 92's TTS stand-in (task 78's image, its own port) renders
twelve corpus clauses (`bench/80/gx10-2/index.json`, chunk_size 8, seed
1234) three ways in one window: alone; while the 27B stand-in decodes a
continuous stream of gist-shaped calls; while it decodes camera-look
calls (the longest shape). Per render: first byte, per-chunk arrival,
total, the buffer-minimum instrument; the 1 Hz record beside every row
with the GPU's utilisation named. The delta against "alone" is the cost
Ryan asked about, in ms per clause and in late chunks, stated as a
bound on a quiet box (the live TTS and the Pi's jitter are not in it).

C.2. The same three ways with the live 4B in place of the 27B, so the
speech cost is a pair too, and the +145 ms of results 78 has a peer.

## Part D: quality, against the bar that exists

D.1. `mind.intent`: task 90's third held-out set (40 lines, the landed
prompt and pre-gates) on the 27B; the 5.2 pass lines; the 4B's held-out
score beside it from results 90 Part D.

D.2. `mind.preoccupation`: task 90's held-out bundles and D.5's three
paraphrase variants on the 27B, the landed prompt and the resolving
gate on, the corrected `resolved_clean`; the 5.3 pass lines; the 4B's
beside it.

D.3. The gist and the camera look: the 5.1 bar needs Ryan's 24 frames
with cards, which do not exist yet. Deferred with a line saying so; the
day he supplies the frames, this part runs on both models in one
window. Until then, no quality claim about vision on either model.

D.4. The floor classifier: 30 invented two-person exchanges (addressed
to the robot, addressed to the other person, ambiguous), expected
verdicts written first; both models' verdicts; the first-failure drive.

## Part E: the plain statement

E.1. Does the 27B fit, what does each call cost on it against the 4B,
what does speech pay while it works, and does it clear the mind bar the
4B fails. A recommendation per consumer (move, keep, or "needs the
frames"), and the swap as a separate brief. The stand-in stopped by PID
and removed; the live Tier B untouched throughout.

## Part F: the second candidate (added 2026-09-24 from Ryan's words)

Ryan, verbatim: "if not fast enough, Qwen3.6-35B-A3B is a much better
model than the 3.5 4b. Performance should be quite good as its MOE, but
3.6 was a big leap over 3.5 overall".

F.1. Now, as a read beside Part A: the checkpoint on the Hub that fits
this engine (repo id, revision, quantisation, size; a vision tower or
not, from its config), and this box's disk room by `df` against size
PLUS the download's working set (CLAUDE.md: workers times the largest
file; the five wrong projections of task 55). Reported before any byte
moves.

F.2. The download starts only if the room holds the size, the working
set and a 100 GB margin; detached in its own cgroup with its own log and
a scheduled read, never a harness background task; worker count chosen
for the disk; `df` before and after. It may run beside the 27B bench
(disk, not GPU), and it is stopped rather than resumed if room runs
short. If the room is not there, the read says so and nothing starts.

F.3. If the 27B fails Part B or Part C (too slow per call, or a speech
cost Ryan would hear), the 35B-A3B runs the same Parts A to D as a
second stand-in in its own window, and Part E compares three: the 4B,
the 27B and the 35B-A3B. If the 27B passes, the 35B-A3B is still run
through Parts B and D once the download is in, because Ryan rates 3.6
over 3.5 on quality and the mind bar is where the 4B fails.

## Hazards

Stand-in only, loopback, never the live unit, its venv or its port; the
checkpoint verified before load; a load that fails is a result with the
error; every load and every arm inside the quiet gate (no synthesis for
10 minutes; Ryan is awake and talks to the robot when he likes; an arm
he speaks across is dropped and rerun); memory read as
`/proc/pressure/memory` and `MemAvailable` together, never `free`
alone; nothing of Ryan's in any prompt, frame or set; the 1 Hz record
beside every row; `bench/99/` under 5 MB, the rest under
`~/bench-archive/99/` with sha256 and path in the results.

## Record

`docs/results/99-tier-b-27b-bench.md`; the fit and the speech cost into
`docs/rules/turn-latency-invariants.md`'s migration checklist as the
Tier B entry.


## Part G: the 16:41Z wedge, and how the next load is taken (added 2026-09-24 17:5xZ)

The first Part A load wedged gx10-2 and silenced the robot for 54 minutes
(handoff 2026-09-24 17:5xZ; CLAUDE.md's GB10 load rule). The brief's
design, a stand-in beside the live engines with no watchdog, was the
author. From here:

G.1. No stand-in load on gx10-2 beside the live 4B, STT and TTS. The
27B (or the 35B-A3B) is loaded only in an ANNOUNCED OUTAGE: the live
Tier B, TTS and STT units stopped for the window (the standing order
covers the downtime; the robot is mute for it and Ryan is told the
window before it opens), the load taken with the 1 Hz record running,
the peak MemAvailable dip recorded as the load's transient, and the
live units restarted after the bench. Part C (speech under load) is then
measured with the TTS stand-in, never the live TTS.

G.2. A WATCHDOG is mandatory: a detached process started before the
load that kills the stand-in by PID when MemAvailable falls under
16 GiB or pressure_some_avg10 exceeds 20, printing both thresholds at
launch and its action to its own log; driven once against a fake
breach before it guards a real load.

G.3. Before any second attempt, a read: whether the vLLM
compressed-tensors loader can be told not to build the BF16-sized
transient (a load-format or quantisation flag, `--load-format`, a lazy
path), or whether the other engine recipe on gx10-1 (the MiaAI / EXL3
runtimes that serve NVFP4 there) loads a 27B within its weights plus a
small margin; the answer decides which engine the bench uses.

G.4. gx10-2's Claude session was lost with the desktop; this task
resumes when Ryan re-establishes it. `bench/99/gx10-2/standin_27b.sh`
sits uncommitted on the box and is committed as the record of the first
attempt with a header saying what it did.


## Part G, amended 2026-09-24 18:0xZ from gx10-2's reads (28899012, 5b5c72de, 2ffe425d, 86bcb136)

- G.3 is STRUCK: vLLM 0.28's NVFP4 paths keep the weights packed and
  process only scales; there is no BF16-sized transient to disable, and
  the load strategy flag is a no-op on local nvme. What took the box was
  a 42.4 GiB HOST-memory phase in 18 s after the weights were resident
  (the profiling forward pass with four images, compile, graph capture
  or fork are the candidates); it is named only by one load in an
  outage with the vLLM log on disk, never from timing.
- Attribution: the brief's design (no watchdog) and gx10-2's arithmetic
  (computed from weight size where results 55:759 held the measured
  signature and results 58:543 the memwatch precedent) share the
  incident; the earlier line that it was "not your arithmetic" is
  withdrawn at gx10-2's request.
- G.1's gate must read `LoadState` before `ActiveState` and refuse on a
  unit name that does not resolve; its first version guessed names on
  the wrong bus, read "not active" as clear, and started the 27B beside
  the live engines (stopped within seconds, no harm). Both refusals are
  driven.
- D.5's 4B stand-in is a load of a KNOWN shape (three prior loads on
  this box in the 1 Hz record): it runs under the watchdog beside the
  live engines at the quiet gate, after gx10-2 reads the prior loads'
  MemAvailable dip from the record and states the headroom. The
  announced outage is for the 27B (and any first load of the 35B-A3B).
- Disk: F.1 finds no room under the 100 GB margin; the decision (a
  removal of DeepSeek-V4-Flash or Flash-Next, or a smaller margin) is
  Ryan's, nothing deleted.
