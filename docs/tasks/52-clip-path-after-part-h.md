# Task 52: the clip path after Part H, read-only: where the big model can take a clip without a voice turn waiting, and where the fast pause or abort lives at every stage

**Boxes:** gx10-1 (Parts A and D) and gx10-2 (Parts B and C); each part
names its box. **Depends on:** results 50 Part H (9f42cb5, 2026-09-20
00:03Z). **Results:** `docs/results/52-clip-path-after-part-h.md`, one
file, each box writing only its own parts under its own heading; raw
under `bench/52/<box>/`. Written 2026-09-20 06:24Z on Ryan's words of 2026-09-20:
"Let's start on the investigation towards the suggestions you have. I'd
strongly prefer a one-model approach on the secondary machine, but the
two model approach could work in the end. However, I foresee that
interfering with the speech interface instead of the text interface,
it might be a narrower scope but I suspect we'll run in to the same
timing issues if we can't have control over a fast pause or abort."

**Nothing in this task touches an engine, restarts a unit, starts a
container or sends a request to :18300 or :8004.** Every read is of
files: the images by task 41's throwaway pattern (`docker create`,
`docker cp`, `docker rm`; never `docker exec`, never the live
container), the repo, the ledger, `docker inspect`, `/proc`. A brief
that could touch docker carries the refusal in its own text: this one
does, and every agent brief written under it carries it verbatim.

## What is already known (results 50), so it is not re-read

- A clip's cost on the engine that receives it is the API server's
  `mm_processor.apply()`, one worker, synchronous: 835 + 108 × frames
  ms at edge 960 (Part C). Video decode is not the cost (12 ms). The
  vision encoder runs in the engine core and is abortable; the abort
  removes a fifth to a quarter of a clip's collision on Tier A (Part F)
  and about seven eighths on Tier B (Part D), because the front end is
  the unabortable part.
- `image_embeds` content parts exist behind `--enable-mm-embeds` (not
  in the live argv; a restart flag); there is no `video_embeds` part in
  the grammar, so a clip as embeddings is N image parts at 1.94× the
  tokens (results 50 "What the API will and will not accept").
- The render server on gx10-2 produces a pixel tensor byte-identical
  to the live front end's (Part H R3), GPU-less, 0.16 to 0.34 s
  send-to-last-byte, speech on gx10-2 unaffected; the consuming route
  `/inference/v1/generate` drops Qwen-VL's sparse `is_embed` mask (8
  non-embed positions per temporal group) and kills the engine (Part
  H). Upstream vLLM `main` still carries the same TODO in
  `token_in_token_out/protocol.py` (`PlaceholderRangeInfo` has offset
  and length only; read by the planning session 2026-09-20 06:24Z), so the fix is
  ours to write, and a pull request upstream is a separate question.
- Two renderers share a multimodal cache key only when started with
  the same `--model` string; `mm_hash` folds it in (Part H).
- :18300 is published on 0.0.0.0 and [::]; the loopback bind is
  Ryan's call, asked and open.

## The reading of Ryan's preference, stated so it can be corrected

"One-model approach on the secondary machine" is read as: the big
model (Qwen3.8-Flash-Next) runs on gx10-2 beside speech, does both
voice turns and clip descriptions, and Tier B is dropped; the brain,
head perception and later the body perception stay on gx10-1 (item 25,
the box reversal). "The two model approach could work in the end" is
read as: Tier B describing clips remains the fallback. His concern is
read as: on gx10-2 the clip's work would collide with STT and TTS
instead of with the text engine, and no layout helps unless every
stage of a clip can be paused or aborted fast when a voice turn
arrives. Part D answers that concern stage by stage; Part C gives the
reversal its numbers.

## Part A (gx10-1): what this build lets the big model accept, and what the patch is

A.1 **The embeds branch for this model.** From the live image's tree
(throwaway read): the Qwen4Exp model class's multimodal input parsing
(`_parse_and_validate_image_input` / video equivalent, or this build's
names), with file:line: does it accept `image_embeds` with
`image_grid_thw`; does any video embeds input exist for this class
even though the API grammar has none; and **deepstack**: how
`deepstack_visual_indexes` features are produced (which encoder layers)
and consumed (which language-model layers), and whether the embeds
input path carries them or silently drops them. If dropped, say what
the model then computes with (the description would be a different
model's, and that is a quality finding, not a latency one).

A.2 **Encoder-cache transfer (EC disaggregation) in this build.**
Results 50 named it once and read nothing. Does this build carry an
encoder-cache connector (search `ec_transfer`, `EncoderCache`,
`kv_transfer_config` with an encoder role, `--ec-transfer-config` or
this build's names)? What runs where (a separate encoder instance
producing the engine's own encoder output, including deepstack, and a
connector moving it); which flags on which side; whether the receiving
engine needs a recreate; whether Qwen3-VL video is supported by it;
and where its collision sits (does the receiving engine still run
`apply()`? does it decode a payload on the event loop?). File:line for
each claim; "not present in this build" is a finding.

A.3 **The `is_embed` patch, scoped as a diff plan, not written.** The
exact lines: `scale_out/render/serving.py` (where
`PlaceholderRangeInfo` is built from the processor's
`PlaceholderRange`, which carries `is_embed`), `protocol.py` (the
field), `token_in_token_out/serving.py:167-176` (the rebuild). The
serialised size of an `is_embed` list for f8 (2,072 booleans) and how
it should travel (a bool list, a run-length list, or a bitmask). What
else `PlaceholderRange` carries that the wire drops. Whether any other
consumer of `PlaceholderRangeInfo` exists (derender). How the patch
would live under `deploy/` against the pinned commit
(0.1.dev20073+g8e685d198), following the existing `deploy/` patch
shape. Estimate of the change in lines, stated as an estimate.

A.4 **The event-loop decode, from the code.** `token_in_token_out/
serving.py:177-183` decodes base64 and msgpack inline. State what
FastAPI does with a 33 MB body before that (parse on the loop or
streamed), whether anything in the path yields, and what the
`--api-server-count` option would and would not do for it (results 50:
kernel-balanced, not content-aware). No measurement; the measurement
belongs to a bench on the test bed Part B names, never on :18300.

## Part B (gx10-2): the engine that is not the robot's

B.1 **Is Tier B a valid test bed for every candidate in A?** From
Tier B's model files on disk (`Qwen/Qwen3.5-4B`, rev 851bf6e8, results
02) and its live argv from `docker inspect` (change nothing):
processor and video-processor classes, `temporal_patch_size`,
`merge_size`, whether its placeholders are the same sparse
Qwen-VL shape (a render of one f5 clip through a throwaway read is
NOT permitted here; read the config and the model class instead),
whether its config has `deepstack_visual_indexes`. If it shares the
shape, an `is_embed` patch, the embeds path and EC transfer can each
be tested end to end against a patched Tier B, and a crash there costs
a fallback, not the robot.

B.2 **Who uses Tier B live.** Its request count over the last 24 h and
the last 7 days from its own log or the ledger (query in the message),
grouped by caller where the log allows; whether anything on the robot's
path reads :8004 today (SEV posts to :18300 since 2026-09-19 05:34Z).
The answer decides whether a Tier B restart is an outage of anything.

B.3 **Room for a second small engine.** Memory and GPU headroom for a
patched Tier B instance started beside the live one on another port
(results 50 Part H gx10-2 section holds the baseline: MemAvailable
57.6 GB, the GPU process set), so a patch can be A/B'd without
stopping the live Tier B. Numbers with the commands; no start.

## Part C (gx10-2): the box reversal, surveyed (item 25)

Read-only numbers for the layout Ryan prefers: the big model on gx10-2
beside STT and TTS, Tier B dropped.

C.1 Memory: the engine holds about 84 GiB on gx10-1 (CLAUDE.md;
results 41) and its n-gram table lives in page cache; against gx10-2's
121 GiB with STT, TTS and Tier B's current footprints from `/proc` and
the GPU process set, with and without Tier B. State the margin and
what would have to move.

C.2 The NVMe and page cache on gx10-2: device, free space, whether the
same bulk-write hazard applies (it does on any box that serves the
table from cache; say what writes gx10-2 does routinely: TTS voice
files, STT models, docker).

C.3 Shared compute with speech: TTS is single-core-bound (results 50
Part D gx10-2 section); which cores and GPU MiB STT and TTS hold now;
what the engine's API server and its front-end worker would compete
with. State what was measured tonight (the render server beside TTS:
first byte 0.575 → 0.561 s, produce +31 ms, results 50 Part H) and what
was not (an 84 GiB engine's front end beside TTS).

C.4 The hop: the brain on gx10-1 calling an engine on gx10-2 over the
200 Gb/s link (RTT 0.42 ms measured, results 50 Part H) against
loopback today; the warm loop and every other :18300 consumer on
gx10-1 listed (brain, SEV, warm loop, console, anything else in the
units and env files), since each becomes a cross-box call.

C.5 What stays: the head link (Pi at 10.0.0.43 to gx10-1) and the
brain's unit; nothing in this part proposes moving them.

## Part D (gx10-1): the fast pause or abort, stage by stage

For each stage of a clip's life, from the code and results 50 only:
who can stop it, by what call, how long the stop takes, and what a
voice turn arriving at that instant waits for. Stages: (1) SEV's
decision to submit (the gate: presence, load duty; is there a "turn in
flight" or VAD signal on gx10-1 SEV could read with no round trip, and
what would it read: the runs table, a health field, the gate.rest
state, the mic gateway's VAD; file:line for what exists, "none" where
none does); (2) the render in flight (a separate process; the voice
turn never queues behind it; the stop is not sending the result); (3)
the payload upload and event-loop decode at the receiving engine (from
A.4; un-abortable; bounded only by frame count, 8 → 6 saves one
temporal group, 6 → 5 nothing); (4) the scheduler (priority
preemption under `--scheduling-policy priority` and the abort route;
what priority voice turns and SEV bodies carry today, file:line); (5)
the vision encoder and prefill (abortable, Part F). The table is the
deliverable; Ryan's bound is a voice turn delayed under one second
worst case, and the table says which stages can hold that bound
today, which can with a patch, and which cannot on any layout.

## Deliverable

`docs/results/52-clip-path-after-part-h.md`: Parts A and D by gx10-1,
B and C by gx10-2, each under its own heading, each claim with file:
line or the command, every count with its query, versions and clock as
CLAUDE.md requires; a closing matrix by the planning session after
both are in: for each candidate (Tier B as is; `is_embed` patch with
the render server; embeds path; EC transfer; the reversal with or
without any of them) the stages of Part D it covers, what it costs to
build, what it needs restarted, and what it does to description
quality. No recommendation is written by a worker; Ryan chooses.

## Rules

CLAUDE.md's, all, and these named: no engine, unit or container is
touched, started or restarted; no request to :18300 or :8004; images
read by the throwaway pattern only, `docker exec` refused; every agent
brief carries these refusals in its own text; a query result is read
in the same call as the sentence quoting it; a constant or a decisive
negative on the first attempt is re-derived before it is stated; one
line to the planning session per push. Clock: reads pushed by
2026-09-20 18:00Z, or the blocker.
