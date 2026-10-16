# Task 194: swap Tier A to nvidia's QAD NVFP4 checkpoint, in stages (gx10-1)

Box: gx10-1 (the engine's box; the download, the stand-in, the cutover).
Results: `docs/results/194-the-qad-nvfp4-engine-swap.md`, raw under
`bench/194/` (nothing over 5 MB; the 1 Hz records under `~/bench-archive/194/`
with sha and path). Author: the planning session, 2026-10-15.
**Serves: none** (the engine under the robot, not its behaviour; its effect is read in stage 4 by Ryan's judgement and the frozen suite). Ryan's ask, verbatim:
"can we switch to this version of the qwen3.8-flash-next model? It's a
quantized aware NVFP4 distillation directly done by nvidia:
https://huggingface.co/nvidia/Qwen3.8-Flash-Next-FP4-Local" and "If yes, I
could plug the direct LAN connection in for download".

## What the model card says (read 2026-10-15 22:3xZ; verify at the card)

`nvidia/Qwen3.8-Flash-Next-FP4-Local`: Qwen3.8-Flash-Next quantised by
quantization-aware distillation with Model Optimizer v0.47.0 (BF16 teacher;
routed experts NVFP4, decoder attention MXFP8); about 96 GiB; GPQA Diamond
91.5 against the BF16's 92.2, ToolEvalBench 88.7 against 89.4. It requires a
provided container because upstream vLLM does not yet read its scale-factor
format: for DGX Spark `eugr/spark-vllm-b12x:latest`, served with
`--quantization modelopt_mixed`, `--kv-cache-dtype fp8`, MTP speculative
decoding (`{"method":"mtp","num_speculative_tokens":4}`), the b12x MoE, linear
and GDN kernels, `--reasoning-parser qwen3 --tool-call-parser qwen3_xml
--enable-auto-tool-choice`. This is an ENGINE swap (new image and new
checkpoint), not a checkpoint swap: `docs/rules/turn-latency-invariants.md`'s
migration checklist (its section "Migration checklist for a new model or
engine") governs every stage, and this brief maps to it.

## Stages

**Stage 1, the download (Ryan plugs the LAN cable in first; say when you are
ready for it).** `df` before; the working set is workers times the largest
shard, so choose the worker count for the disk; the download runs DETACHED in
its own cgroup (a transient `--user` unit or `download-weights.sh`'s container
form), never as a harness task, with a scheduled read of its log and a
ceiling; `df` after; the revision recorded. Checklist item 1 BEFORE the boot:
`config.json`'s quant method and groups, the safetensors index (where the PLE
table's files are, dtypes, scales), and whether the b12x loader accepts the
layout (the card's discussions may say). Checklist item 2: tokenizer and chat
template hashed against the live checkpoint's; a difference changes the seal
and every token count, and `tests/rules/test_align_head_candidate.py`'s
tokenizer glob gains a case (state its count).

**Stage 2, the image.** Pull `eugr/spark-vllm-b12x` and PIN IT BY DIGEST
(`latest` is not a version); record the image id, its vLLM provenance
(checklist item 10: the version string and the build, read from inside by
`docker create` / `docker cp` of named files onto `/dev/shm`, never `docker
exec`), and whether any of the nine d9d10 patched modules has a counterpart
there (they bind over a different image and do not carry; each is a named
deviation, kept or dropped). The pull is a bulk write on the engine's NVMe:
take it inside the stand-in's outage, and read `mincore` on the live engine's
resident set before and after (the n-gram rule's re-dating clause).

**Stage 3, the stand-in, in an announced outage (his standing word; the
cost counted).** Tier A STOPPED (the restart timer armed before the stop,
driven once), the stand-in started on another port under a WATCHDOG (kills by
PID at a stated MemAvailable floor and pressure line, both printed), the 1 Hz
memory record running from before the start (the host-memory transient of a
load is read from the record, never computed from the weights; this is a 96
GiB checkpoint plus MTP plus FP8 KV on a 121 GiB pool with the brain
running). Argv built FROM THE CARD'S OWN SERVE LINE for this image and checkpoint, with
the live argv diffed against it to state the robot's divergences (CORRECTED
2026-10-16 after two attempts died on inherited tokens; the original wording,
'as the diff from the live argv', was wrong for an engine whose image and
checkpoint both change), every divergence named, loopback binds for the API and vLLM's internal sockets,
`--gpu-memory-utilization` chosen from the record and not the card's 0.975
(the card's box has no brain beside it). Checklist item 4: the start lines
read (attention block, KV pool, concurrency, listeners), the restart policy
proved by read-back. Checklist item 6: MTP is the card's whole point, so it is
ON for the bench with invariant 2's withheld-block question measured (the
first warm's `cached_tokens`, the seal against the block) rather than assumed
either way; a finding, not a default. The first request is production's exact
shape (`chat_template_kwargs.enable_thinking: False`, the tool list, a cached
prefix of six blocks), never a stand-in payload.

**Stage 4, the bench against the live engine, interleaved.** TTFT and decode
rate on the frozen conversation suite (task 60's protocol) with the control
interleaved; tool-call parsing under `qwen3_xml` against the robot's tool
calls (177's full list); the social bid's cache behaviour (172's shape); the
`/tokenize` parity; the thinking flag honoured. Checklist item 8: Ryan's
judgement of coherence decides the model; the suite decides latency and
regressions. Checklist item 9: the memory watch for the first hours.

**Stage 5, the cutover, only on a green stage 4.** Through the live-plan
tooling with its image baseline moved to the new digest as a reviewed change
(the tripwire then guards the new baseline, the old in the comment with the
date), `create-stopped`, `check-stopped`, stop and RENAME the old container
(never `docker rm`). Checklist item 5: `BRAIN_PREFIX_BLOCK` and
`BRAIN_HISTORY_MAX_BLOCKS` re-resolved from the new serve line and confirmed
against a day's `cached_tokens` GCD, set in `brain.env` and
`deploy/brain.env.example`; the model lock to the served id and revision; the
quiet gate reads the port from the new argv. The argv sweep of `docs/results/`
for claims about the old engine's flags, with dated corrections. The
`mincore` note in CLAUDE.md re-dated. Checklist item 7's refit named for when
800 clause-0 rows exist.

## Constraints (in this brief's text for every agent)

No `docker exec`; image reads by name onto `/dev/shm`; no bulk write to the
NVMe while the live engine serves except inside the announced outage; the
download detached and read on a schedule; the restart timer armed before any
stop; `-m "not live"` on test commands; the live session is never a bench;
secrets never on a command line; `VACUUM INTO` for any store snapshot; the
step line names the span and the mode.

## Acceptance

Results 194 per stage with the checklist items ticked by measurement, the
stand-in's memory record, the interleaved bench table, Ryan's read, and the
cutover's step line or the stated reason it was not taken. Report once per
stage boundary that needs Ryan (the cable; the coherence read) and once at
done.
