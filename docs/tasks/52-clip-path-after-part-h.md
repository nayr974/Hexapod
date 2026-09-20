# Task 52: the clip path after Part H, read-only: where the big model can take a clip without a voice turn waiting, and where the fast pause or abort lives at every stage

**Boxes:** gx10-1 (Parts A, D and E) and gx10-2 (Parts B and C); each part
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

## The reading of Ryan's preference (corrected 2026-09-20 06:36Z)

Ryan, 2026-09-20: "When I say 'one model approach', I mean the big
model runs on GX10-2 and speech is moved to GX10-1. My intuition is
that the text interface is more intensive than the speech interface if
the GPU needs to be shared with other activities, and the GX10-1 is
the busier box. This may not be true, in fact, and might deserve
measuring." So the layout under survey is: **gx10-2 runs the big model
(Qwen3.8-Flash-Next) alone**, voice turns and clip descriptions both,
Tier B dropped; **gx10-1 runs the brain, head perception, STT and TTS**,
and later the body perception. The head link and the brain's unit stay
on gx10-1. "The two model approach could work in the end" is read as:
Tier B describing clips remains the fallback if the one-model layout
cannot hold the bound. His timing concern stands as before: no layout
helps unless every stage of a clip can be paused or aborted fast when a
voice turn arrives; Part D answers that stage by stage. His intuition
about GPU sharing is a hypothesis this task gives numbers to and a later
window measures; Parts C and E state what is known and what is not.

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

## Part C (gx10-2): the big model alone on this box, surveyed (item 25)

Read-only numbers for gx10-2 as the engine's box with nothing else on
it.

C.1 Memory: the engine holds about 84 GiB on gx10-1 (CLAUDE.md;
results 41) and its n-gram table (47.68 GiB, about 6 percent resident,
results 41) lives in page cache; against gx10-2's 121 GiB with STT, TTS
and Tier B gone. State the margin, and the margin if Tier B stayed as
the fallback (its footprint from `/proc` and the GPU process set today).

C.2 The NVMe and page cache on gx10-2: device, free space, what
routinely writes to it (docker, logs), and the bulk-write hazard
restated for this box, since the table would be served from its cache.

C.3 What leaves: STT (nemotron, :18801) and TTS (the qwen3-tts-vc
container, :8013) as they are installed here: units, images or venvs,
model files and their sizes on disk, env files (names only, never
contents), GPU MiB and RSS today (the process set of results 50 Part
H), CPU cores TTS holds (single-core-bound, results 50 Part D). This is
the manifest gx10-1 would need to receive them; nothing is copied.

C.4 The hop: every consumer of :18300 on gx10-1 today (brain, SEV, the
warm loop, the console, anything else in the units and env files;
gx10-1 lists them in E.4) becomes a cross-box call over the 200 Gb/s
link (RTT 0.42 ms, results 50 Part H [correction 2026-09-20 07:00Z: that
figure was never in results 50; it was gx10-2's two-packet ping of
2026-09-19 22:48Z quoted from chat by the planning session; task 52
C.4 and E.4 measure min 0.155 to 0.175 ms, mean 0.66 to 0.73 ms]).
State the link's address on this
side and what would bind to it.

C.5 The clip path on this layout: the render server, if used, would run
on the same box as the engine (it needs the same `--model` string,
Part H), so the render-side work competes with the engine's own API
server for CPU and memory here rather than with speech; state the
cores and memory it took in Part H (2.49 to 2.68 GiB, 118 percent CPU)
against this box's 20 cores with nothing else on them.

## Part E (gx10-1): speech beside the brain and perception on this box, surveyed

Read-only numbers for gx10-1 after the engine leaves and STT and TTS
arrive.

E.1 Memory after the engine: what the 121 GiB pool holds today by
process (`/proc`, the GPU process set) and what it would hold with the
engine's 84 GiB and its page-cache table gone and STT and TTS's
footprints (from C.3) added; the margin for the body perception to
come (OAK depth, lidar, ROS 2; no numbers exist for them yet, say so).

E.2 The GPU today: what head perception holds at 14 Hz (its TensorRT
engines, MiB, and its duty from the ledger or its own health), what the
engine holds, and therefore what STT and TTS would share the GPU with
after the swap. Ryan's intuition, verbatim in the brief's reading
section, is the hypothesis: state what today's numbers say about it
and what only a window can settle (speech first-byte and STT final
latency beside perception under load on this box, against the same
beside nothing on gx10-2; a design for that window, not the window).

E.3 What STT and TTS need here: docker on this box (present, the
engine runs in it), a venv or image for nemotron, the audio path. The
audio hops today: the Pi's mic to the gateway on gx10-1 to STT on
gx10-2 and back; TTS bytes from gx10-2 to the gateway to the Pi. State
each hop's transport from the code (`gateway_voice`, the TTS client in
`tts.py`, the STT client) and which hops the swap removes.

E.4 The :18300 consumers on this box, listed with file:line or unit
line: the brain's `BRAIN_TIER_A_URL`, SEV's `PERCEPTION_SEV_URL`, the
warm loop, the console, anything else; each becomes a cross-box call in
the one-model layout. Loopback today against the link (the brief's
0.42 ms carried a false citation, corrected above): state it
as a number, not a concern.

E.5 What stays: the head link (Pi at 10.0.0.43 to this box), the
brain's unit, perception; nothing in this part proposes moving them.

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

`docs/results/52-clip-path-after-part-h.md`: Parts A, D and E by gx10-1,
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
