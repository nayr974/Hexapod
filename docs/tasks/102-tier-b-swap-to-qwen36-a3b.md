# Task 102: Tier B becomes Qwen3.6-35B-A3B on the 8e685d198 build (gx10-2, then gx10-1's read)

Box: **gx10-2** for the unit and the swap; **gx10-1** for the brain-side
reads after it. Written 2026-09-24 by the planning session from results
99 Parts I to K and gx10-2's unit-shape read. Ryan's direction, verbatim:
"3.6 MOE seems like a far better fit for a tier B model ... we'd just
have to find the right recipe" and "let's keep trying to get one of those
two models loading".

## What is established (results 99)

`unsloth/Qwen3.6-35B-A3B-NVFP4` @739af1e7 serves on gx10-2 inside the
`vllm/vllm-openai:qwen38-flash-next` image (vLLM v0.1.dev20073+g8e685d198)
with no patches, no PLE offload, no MTP, at `--gpu-memory-utilization
0.35`, `--max-model-len 16384`, `--max-num-seqs 4`, `--max-num-batched-tokens
2048`, `--kv-cache-dtype fp8`, `--mamba-ssm-cache-dtype bfloat16`,
`--skip-mm-profiling`, `--limit-mm-per-prompt '{"image":1,"video":0}'`,
a 60 GiB container cap: init 91 s, KV 16.51 GiB, MemAvailable 68 GiB
beside it. On the five production shapes with thinking off it is the
fastest of the three models measured (floor classifier 287 ms e2e against
a 1.0 s deadline; gist 212 ms against the 4B's 1,130; intent 355 against
1,625; describe 929; preoccupation 1,242). On the mind bar: intent 0/28
false positives, 12/12 recall; preoccupation clean on 2 of 3 wordings
with full recall (6/6 on every set), its two misses the h07 shape the
resolution check (on in production) catches. vLLM 0.28.0, the live 4B's
venv, kills every Qwen3_5 load in `profile_run` (twelve of twelve).

## Part A: the unit (gx10-2)

A.1. A new `--user` unit file under `deploy/gx10-2/`, `tier-b-vllm.service`'s
successor, honouring the contract gx10-2 read from the live unit and its
consumers: served name `tier-b`; bind `${HEXAPOD_BIND_ADDR}:8004` (the 1 Hz
sampler probes `http://192.168.200.2:8004/metrics`, `hexapod-1hz-sampler.py:26`,
and gx10-1's brain is the other consumer; never loopback); `Type=simple`,
`Restart=always`, `TimeoutStartSec=900`; `EnvironmentFile` box.env then
the optional speech-box.env (the key never on an argv); the log dir
`ExecStartPre`. Container specifics: `ExecStartPre=-docker rm -f <name>`;
`ExecStart=docker run --rm --name <name> --network host --restart no
--memory 60g --memory-swap 60g ...` with the argv above (the served
address is the p2p address inside the container under host networking);
`ExecStop=docker stop <name>` so a unit stop stops the container
(results 58:543 records a container outliving its supervisor);
`ExecStartPost` polling `:8004/v1/models` until it answers or
`TimeoutStartSec` expires, so `active` means `serving` and TTS's
`Requires=` is satisfied by a live endpoint, not a starting one. The
watchdog runs as its own `--user` unit beside it on the CONTAINER path
(docker kill by name), floor 16 GiB / pressure 20 with the dwell (the
three-up shape's steady state is ~60 GiB, so 16 is far below normal and
above the morning's wedge).

A.2. The way back is the existing `tier-b-vllm.service` file, untouched
on disk; the swap is `systemctl --user disable --now tier-b-vllm` and
`enable --now` of the new unit (or an overlay); reversing it is the two
commands the other way. Both written in the unit's header and in the
results. The API key handling is the live unit's, unchanged.

A.3. `deploy/models.lock` gains the 35B checkpoint's 19 entries (task 99
F.2 verified them); `deploy/models.md` records the model, revision, image
and build.

A.4. (Added 23:56Z.) The one edit the swap additionally needs, named:
`tts-qwen3-vc.service:213` `Requires=tier-b-vllm.service` must point at
the successor unit (or at a shared alias both units provide), or TTS
holds the old unit up; the edit is part of Part B, made by the parser
route with a backup and reversed with the way back. `Requires=docker.service`
is not expressible from a `--user` unit (systemd-analyze rejected it);
`After=` only, as TTS does. Part A landed at bbc2dce0 / 62f0cd47, inert:
the unit installed and verified, not enabled; check-models.sh reads 18/18
on the new label and STT's label still 20/20.

B.0. THE SWAP WAITS FOR RYAN'S OWN WORD in gx10-2's terminal (as the 4B
load, the deletion and the push did). The planning session had said
"nothing swaps tonight" and then ordered Part B on the standing order;
gx10-2 held, rightly: a Tier B model change is a design decision, the
35B has never run beside STT and TTS, and the trial day should start
when Ryan is there to hear it. A relayed word is not the approval.

## Part B: the swap (gx10-2, announced)

B.1. Step line to the planning session (units, expected length ~5 min of
mute for TTS's dependency, the way back). Stop `tier-b-vllm`; start the
new unit; `ExecStartPost` answers; TTS restarts through its `Requires=`;
confirm all three from gx10-2 and ask gx10-1 to confirm from its side
(Tier B 401, TTS 200, STT answering over the link). The 1 Hz sampler's
tierb probe checked on the first boot (metric names are a build's
choice). Knobs printed from the container's own argv and the unit's
`systemctl --user show`.

B.2. If `ExecStartPost` times out or the watchdog fires, the way back is
taken at once and the result is the log's last line.

## Part C: the trial day (both boxes read; nothing changes)

C.1. gx10-1, on Ryan's turns over the next day (session reachy only,
bench excluded): the floor classifier's live latency and verdict
distribution against the 4B's last day; the gist's `call_ms` and chars;
`intent_call` rows; `reflective_pass` by outcome including the check's
firings; TTFT on Ryan's first requests unchanged (Tier A is untouched);
and speech: `underruns_speech` per reply from body 0.8.4, the TTS timing
lines' first-byte, against the day before, with the 1 Hz record beside
(Tier B busy share, GPU utilisation during syntheses). The daily
contention summary at 00:05Z covers the same.

C.2. Ryan's ear: whether the robot's replies about the room, its
follow-ups on things he said he would do, and its unprompted remarks read
as the better model, in his own words; and whether speech skips.

C.3. If speech degrades audibly or `underruns_speech` rises against the
day before, the way back is taken and the finding recorded; the 4B is
not deleted.

C.4. (Part C's first read, 2026-09-25 02:42Z, results 102 at 6aec70b5; the
day-two read amended from it.) Readable now: every Tier B consumer with
rows on both sides is 2.3 to 3.5x faster with identical prompt tokens
(gist 848 to 362.5 ms p50 at 340 prompt tokens both sides, p90 1,140 to
525; predict 4,592 to 1,323; preoccupation 5,265 to 1,643; intent 1,052
to 371; the check 1,074 to 392), 177 engine requests with 0 length, 0
abort, 0 error, 0 preemptions; Tier A TTFT on Ryan's turns untouched.
NOT readable, and C.1 corrected: the floor classifier has produced NO
verdict since 2026-09-21 because `gates.py:1510-1516` returns on solo or
name-hit before `_classify`, so with one person in the room it is never
called; it is absent, not slower, and the day-two read needs a second
voice or a driver. The resolution check ran on 5 of 5 passes (374 to 395
ms against 1,061 to 1,083) and refused nothing, because no pass offered a
resolved concern: untested on the rows, neither confirmed nor refuted;
the day-two read presents an h07-shaped concern deliberately. intent_call
is n 4 in one burst, and its `gate` column is NULL on all 19 rows ever:
task 90's pre-gate has never fired (a finding for task 104). Speech:
nothing he would hear (TTS first byte 531/568/684 against 557/583/688;
underruns_speech 0.857 a reply at n 7 against 0.708 at n 24, max 1
against 3, not a difference this n can call; the field is younger than
the baseline). CONFOUNDS named: the 4B's last day was not a clean 4B day
(task 99's windows lost 134 of 360 gist calls; a 0-of-138 against
226-of-360 comparison is STRUCK wherever it appears); the 60-token
ceiling landed at the perception restart; three instruments are younger
than the baseline; the 01:54Z style restart sits inside the post window.
Swap record corrected: ~5 min 20 s from process start to serving (not the
bench's 91 s), two engine starts in the window (the unauthenticated-200
fix), 9 gist calls lost to connection refused, no turn of Ryan's in
flight. mind.loom and mind.reverie have 0 post-swap rows (the slowest
consumers, unmeasured). The 1 Hz record is gx10-2's to read (Tier B busy
share and GPU utilisation during syntheses).

C.5. (gx10-2's half, 2026-09-25 02:45Z, 8930ce9e.) The swap window from the unit's
journal: process 1 (container 427031) served 00:06:53 to 00:08:09Z WITH NO
KEY FORWARDED, and the 00:07:37Z gist landed on it: the first production
call on the new model was answered by the unauthenticated instance (bound
to the p2p address, so the exposure was the link and the 76 s); process 2
(container 429979) started 00:08:11Z and has served since 00:13:20Z; my
"serving 00:12:32 to 00:13:32Z" was wrong twice. The record since 00:14Z
(9,007 samples): Tier B busy 1.2 / 0.6 / 1.0 percent by hour, MemAvailable
min 56.36 GiB, pressure never above 0.00, watchdog breaches 0, the engine
50,697 MiB steady; a synthesis drives the GPU to 95 to 96 percent while it
decodes and 0 between turns (mean 2.32 percent), and moves MemAvailable
not at all: TTS costs GPU time, not memory. No turn-latency figure taken
from the record.

## C.1's precondition, corrected (2026-09-25 08:45Z, from gx10-1's results 96)

A second voice does not reach the floor classifier: on turn 7573
(05:46:12.279Z) diarization attributed `speaker_2`, and the gate still
read `floor:solo` on that turn with no classifier call (`floor:solo`
speaker_1 at 05:45:47, speaker_2 at 05:46:12, None at 05:48:31; zero
`model_gateway` rows with `tags.kind` since 05:40). Either the room model
saw one person throughout or `score.solo` does not consult the speaker.
RULED: before anyone waits on a second person for the day-two read, gx10-1
establishes at file:line what `score.solo` reads (`gates.py:1510-1516`
and its inputs) and states the condition that actually reaches
`_classify`; if it is the room's person count, the read needs a second
PERSON in view, and the brief says so; a driver is the alternative.

## C.1 answered at file:line (2026-09-25 08:48Z, gx10-1, a519491a)

`solo = n_present <= 1` (`gates.py:900`), and `n_present` is its only
input; `n_speakers` is computed (`:1490`) and reaches only `theta`
(`:902`), never the bypass; the order at `:1511-1513` is `name_hit`, then
`solo`, then `_classify`, so a solo verdict returns before the classifier
is reachable. `n_present` is the CAMERA's: `n_present_from` (`:512-524`)
reads `room_now` as people + unknowns, and FAILS OPEN TO SOLO (returns 1)
when the room mapping is absent or its `ts` older than
`floor_n_present_fresh_s` ("the floor gate must never mute a one-on-one
chat over a dead perception file"), correct for the robot and fatal for
the measurement: a blind-perception window cannot gather classifier rows
either. This explains 7573 completely. THE DAY-TWO READ'S CONDITION, in
these words: a second PERSON IN VIEW with `room_now` fresh (people +
unknowns >= 2) and no name in the utterance (a `name_hit` also returns
first). A second voice is not sufficient and never was.

## Hazards

A model swap on the speech box is a publish: the step line, the way back
named, the watchdog up, the log on disk. The bind is the p2p address,
never 0.0.0.0 and never loopback. The 4B's unit and checkpoint stay. No
text of Ryan's in any results row. The image and build are pinned by
digest and version string in the unit's header (a byte-identical file is
not a byte-identical tree).

## Record

`docs/results/102-tier-b-swap-to-qwen36-a3b.md`; the migration checklist
in `docs/rules/turn-latency-invariants.md` gains the Tier B entry (the
build that serves the Qwen3_5 family on this box, and the one that does
not); `docs/rules/brain-core.md`'s Tier B section updated.
