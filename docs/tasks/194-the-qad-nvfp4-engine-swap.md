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
either way; a finding, not a default. SUPERSEDED 2026-10-16 18:07Z (the planning
session's ruling at gx10-1's stage 4 design): MTP is OFF for stage 4, as it was
for the boot that served (`194c-boot.log:46` `speculative_config=None`,
`standin_create_c.sh:504`) and as the migration checklist's item 6 says ('MTP
off until the withheld block is handled', `turn-latency-invariants.md:1026`);
the withheld block is what S3.2 found moving 1600 to 2960. The live engine runs
without MTP (mtp0), so stage 4 compares like with like, and the ON sentence
above was written before stage 3 found the block. The MTP arm is STAGE 4b, on
the stand-in, after the withheld-block question has a measured answer; a green
stage 4 licenses a cutover to a non-MTP candidate equal in features to the live
engine, and decision 80's 'when' carries that the card's headline feature is
untested until 4b. The first request is production's exact
shape (`chat_template_kwargs.enable_thinking: False`, the tool list, a cached
prefix of six blocks), never a stand-in payload.

**Stage 4, the bench against the live engine, interleaved.** (RULED 2026-10-16 18:07Z on
gx10-1's design: the bracket L1, B1, L2 on one port with producers held about
38.5 minutes is the finest affordable interleave, because one boot costs 3x one
arm; `L2 - L1` is the box's own drift over the span, with the escalation rule
fixed in text before L1 runs. Two engines at reduced GMU is infeasible: live
weights 68.30 GiB plus candidate 70.64 GiB is 138.94 against 121.61 available
before any KV. The hold is taken AS SOON AS THE HARNESS REPAIRS ARE GREEN, not
held for the 09:00-14:00Z empty band (Ryan, 2026-10-15: the robot being offline
is never a concern); announced to gx10-2 before the stop; the cost line is held
minutes times his voice/web arrival rate at that hour over the three adjacent
days, plus the jobs the grid names, because a stopped brain writes no `runs`
row and `TierUnavailable` is zero by construction on every arm. Two harness
repairs first: `suite.py:62` calls the deleted `GatewayConfig.default()`, and
`run.py:18,23` hardcode `qwen38-flash`, so on the candidate arm every call
returns the LIVE engine's serve stamp as the candidate's and the boot-identity
guard at `:118` compares the stopped container to itself; `--container` becomes
required with a `State.Running is True` assertion. Records are read from
origin, never from the live checkout, which sits at the last receipted commit
by design and was 37 commits behind when an agent read results 194 there.) TTFT and decode
rate on the frozen conversation suite (task 60's protocol) with the control
interleaved; tool-call parsing under `qwen3_xml` against the robot's tool
calls (177's full list); the social bid's cache behaviour (172's shape); the
`/tokenize` parity; the thinking flag honoured. Checklist item 8: Ryan's
judgement of coherence decides the model; the suite decides latency and
regressions. Checklist item 9: the memory watch for the first hours.

**STAGE 4 CLOSED 2026-10-16 21:10Z (gx10-1): green on the bracket's own rule (D < 0.5*E on
every case; depth 1 the whole experiment; the quality cases n=1 and not
headlined; the warm speedup partly a different prefix-cache hit). STAGE 5 IS
BLOCKED on a finding from the same run, not on latency: the forced 2960 block
is in the boot log and the instrument the brain's seal rests on cannot see it
(RE-WORDED 2026-10-16 22:01Z on gx10-1's correction: `cache_config_info.block_size` DOES
read 2960 on the candidate, from its own pre-arm bank; the earlier '4 on both'
was the live engine's reading carried over unchecked. The instrument that fails
is invariant 1's `cached_tokens` GCD: 1600 on live, 1 on the candidate, 104 of
104 values violating both moduli; and `block_size` cannot replace it because it
reads 4 on live against a measured 1600). Checklist item 5 below cannot be done
as written against this engine, and the brain's prefix seal rests on the same
quantisation; before any cutover the block-quantisation question is answered
(does this engine quantise its cache hits at all, and what does the seal align
to) and the invariant's instrument re-derived. The same image also booted 21.5
percent smaller in KV than the morning's boot (468,733 against 596,603 tokens);
no one-boot capacity claim is made. Results 194 carries the figures.
CORRECTED 2026-10-16 22:01Z (gx10-1's results agent, from the rows): THE LATENCY RESULT
REVERSES. The candidate's 96 warm rows are bimodal (60 cache hits at 70.7 ms, 36
total misses at 9,774.9 ms); over the identical 96 bodies it spends 356.3 s
against L1's 240.5 s and L2's 237.9 s, +48.2 percent, and +25.9 percent over all
144 rows; on the two rows where neither engine hit the cache it is 4.6 and 6.6
percent slower. The per-case medians hid a 36-row mode. D < 0.5*E still holds on
every case. Capacity is settled from the CONTROL: the live engine's own KV swung
654,602 to 881,894 tokens (+34.72 percent) across two boots of one container,
larger than the candidate's swing; KV is the remainder after weights plus
non-torch memory (70.64 against 72.7 GiB on the two candidate boots). Stage 5
now has two reasons to wait: the GCD instrument, and a candidate slower in
aggregate under production's own prompts.**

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
