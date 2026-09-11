# Task 28: Qwen3.8-Flash-Next on one box as the robot's brain

For both workers: `gx10-1` serves the model and the brain; `gx10-2`
serves speech and Tier B, as task 19's layout. Ryan's word on
2026-09-10: "let's test it on one box and see if performance is
acceptable with MTP off." The direction behind it (DESIGN-SUMMARY 8.1,
2026-09-10): the walking layout is one box for the language model and
one for everything timely, so the single-box brain is the one that
matters, and the pair is for docked time.

The recipe: `github.com/blazux/qwen3.8-Flash-DGX`, hybrid mode (NVFP4
experts, fp8 side layers), its image `vllm/vllm-openai:qwen38-flash-next`
with the author's ten GB10 patches, the RadixArk NVFP4 checkpoint (about
126 GiB, plus the hybrid side layers), OpenAI-compatible on `:18300`.
The author's numbers, all with MTP=2: hybrid decode about 37 tok/s,
prefill 2,400 to 2,900 tok/s, **1.4 s TTFT on a cached 20k prefix**, KV
pool about 630k tokens at `GPU_MEM=0.80`, 262k context native. The
expectation this task tests, stated before the measurement: the 1.4 s
is the drafter keeping the last prefix block out of the cache (task 03
measured the same on the 27B; decision 16 turned the speculator off on
the interactive tier and aligned the prefix, TTFT 1.0 s to 0.24 s), so
with MTP off and the prefix aligned to this engine's block, first-token
time on the brain's real prefix should be well under a second, at the
cost of decode speed. If it is not, the 1.4 s is something else.

Rules that stand: the relaunch handshake for the pair's teardown;
readiness by a real completion, `/health` is decoration; `printenv` from
a created container; no `mstflint`; no sudo by a worker (page cache by
the fadvise pass; the recipe's own cache advice is read, not run as
root); stop by PID; constants read from the running engine or set
explicitly with their source (section 9's rule); no watchdog on a
serving engine except the head-style throughput term if one is wanted;
nothing over 5 MB under `bench/`; no token in any commit. Results
`docs/results/28-qwen-single-box.md`, each box under its heading, raw
under `bench/28/<box>/`.

## Part A: the pair down, task 19's layout back (both boxes)

1. gx10-1: task 27 stops where it is: Part A's arithmetic recorded, Part
   B's code committed with its tests if written, nothing of Part D run
   against the pair; its trace runs on this layout only if the voice
   needs it. Then the handshake teardown of the pair with both logs.
2. gx10-2: after the head is down, re-link and `enable --now`
   `tier-b-vllm` (its overlay, the restore list in results 24); TTS and
   STT stay as they are on 192.168.200.2; the three `/health` on the
   fabric address; MemFree and GPU memory with the three resident (task
   17's 26 GiB is the expectation).
3. gx10-1: rank 1 down, MemFree over 110 GiB, the brain stopped.

## Part B: inputs (gx10-2 downloads, gx10-1 receives, as task 25)

1. The image: digest from the registry before the pull on both boxes,
   matched after. Record the vLLM version it carries and the author's
   patch list from the repo at a recorded commit.
2. The checkpoint, downloaded on gx10-2 **into the Hugging Face cache
   layout, not `--local-dir`** (corrected 2026-09-10 22:30Z: the recipe's
   `serve.sh` and `prepare-hybrid.sh` resolve the model only through
   `hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/refs/main` and
   `snapshots/<rev>/` and mount `$HF_CACHE:/hf`; a `--local-dir` tree
   fails "checkpoint not found", and the hybrid step's "~13 GB more
   disk" holds only when the snapshot is symlinks into `blobs/`, since
   its `cp -a` on a real-file tree copies all 126 GiB and would fill
   gx10-1. Task 25's `--local-dir` was right for a checkpoint served by
   path; this recipe's tooling is built on the cache layout. The same
   decision reverses sign between two tasks.) Verified per blob against
   the Hub's hashes, served on the fabric as the whole `models--`
   directory with `index.txt` over the real files and a separate
   symlink map; gx10-1 receives into the `HF_CACHE` it points the
   recipe at, rebuilds the links from the map, verifies again, and then
   runs `prepare-hybrid.sh` (about 13 GB, ten minutes). gx10-2 stops its
   server by PID and deletes its copy (it created it). Disk before and
   after on both.
   Read the recipe for what the hybrid mode's "PLE table served via NVMe
   mmap" needs on disk and in page cache, and record it: 48 GiB of
   memory-mapped table is 48 GiB of page cache this box will want to
   keep, on a box where CUDA follows MemFree (task 04).
3. The recipe's `serve.sh` read in full; every knob it takes (`MODE`,
   `MTP`, `YARN`, `CTX`, `GPU_MEM`, `EXTRA`, `DET_TOPK`, the draft
   vocabulary) listed with the value this task uses and why; how MTP is
   turned off (a value of 0, or the speculative config removed; if the
   script cannot, the `docker run` it generates is copied and edited,
   marked as in task 24, comments above the command). The author's
   `--long-prefill-token-threshold 1024` for responsiveness under
   concurrent prefills is taken. `--api-key` is not set for this test;
   the exposure is the LAN's, recorded.

## Part C: serve on gx10-1

1. `MODE=hybrid`, MTP off, `YARN=0`, `CTX=131072` (the brain's turn is
   under 27k; 128k leaves the long-context ability the model has without
   YaRN's cost), `GPU_MEM` chosen from the recipe's KV arithmetic to
   leave about 30 GiB of the box free with the brain resident (start at
   0.70 and record the KV line), `DET_TOKK=1` as shipped, bound on
   loopback and the fabric address only, port as the recipe ships.
   `printenv` from the created container. Readiness by a real
   completion. Record: boot time, the "Available KV cache memory" line,
   the engine's block size from `/metrics`, MemFree and GPU memory after
   warm-up, and the page-cache residency of the mmap table (`Cached`,
   and whether decode slows when the fadvise pass evicts it, one test).
2. One image request through the API with a small PNG (the vision
   question): does the image load and answer, and at what wall time; if
   the image refuses image input, the exact error, and the vision
   variant of the recipe if one exists, recorded not tried.
3. Standalone, before the brain: single stream at temperature 0, warm,
   three runs each of count-to-100, code and prose, tokens per second
   with MTP off; the same three with MTP=2 in a second launch, so the
   cost of turning the drafter off is a number of ours (the recipe says
   37 with, about 31 without the reduced vocabulary; ours is what it
   is). Then MTP off stays.

## Part D: the brain on it (gx10-1)

`brain.env`: Tier A at the Qwen server, its served model name; Tier B at
gx10-2's `tier-b` on the fabric with its key; TTS and STT on
192.168.200.2 as now; `BRAIN_PREFIX_BLOCK` set explicitly to **800**
(corrected 2026-09-11 02:10Z: this engine's `/metrics` reports
`block_size="4"` with `_block_size_resolved="True"`, which is wrong; its
log says "Setting attention block size to 800 tokens to ensure that
attention page size is >= mamba page size", and a two-call cache probe
confirms it: 1,600 of 2,218 tokens hit on the second call, two whole
800-token blocks, the trailing partial block uncached. Following the
brief's "from `/metrics`" would have sealed the prefix on a 4-token grid
and it would never have cached, destroying E.1's number. Rule: the block
size comes from the engine's log and a cache probe, never from
`/metrics` alone); the tool parser the 27B used was `qwen3_coder`, the
recipe's image runs its own flags, so a tool-bearing turn is tested and
recorded as in task 26. The brain by its unit (its barriers wait on
gx10-2's engines), the robot's sockets, readiness by a spoken harness
turn. Record the first turn's prefix alignment line and the `/metrics`
prefix-cache delta on turns two to ten.

## Part E: the numbers

1. **TTFT on the real prefix**: ten harness turns, `send -> first
   delta` p50 and p95, against the 27B's 0.24 s (task 12), the pair's
   0.79 s (task 26), and the recipe's 1.4 s. This is the number the task
   exists for.
   (Note 2026-09-11 16:22Z, after Part F's table: the pair's 0.79 s is
   the ten-turn harness arm, 0.792 s, which was on disk under bench/26
   but not in results 26 until its dated addendum that day; results
   26's 0.550 s is Ryan's six spoken turns, another population. The
   27B's 0.24 s is task 12's and was not opened for the table, whose
   27B cells cite results 15 and 19, 0.609 and 0.866 s.)
2. Task 19 Part B's trace, three cells (engine idle; engine decoding one
   reply for a second session; two replies), three runs each: TTS is on
   the other box, so the expectation is task 19's remote cells, first
   chunk about 576 ms and 1.27x real time in every cell; any departure
   is the head link or gx10-2's own load and is said so.
3. `run_turns.sh --out bench/28/gx10-1/turns` (task 27 adds the flag; if
   it has not, add it here), ten turns, the task 15 table plus decode
   rate and the prefix-cache delta; GPU power on both boxes.
4. Ryan's turns: ten or more, the table, a tool question, an image if
   the vision path works, and his verdict, which is the acceptance.

## Part F: the state and the comparison

One table, three brains on the same instrument: the 27B (tasks 15 and
19), the pair (task 26), Qwen with MTP off (this task): first token on
the cached prefix, first audio, underruns per 100 chunks, decode tok/s,
GPU memory left on the brain's box, and a line for vision. The state
stays as it is if Ryan's verdict is good (the robot on Qwen, speech and
Tier B on gx10-2, the pair's checkpoints on disk for docked time), with
its restore lines; if not, the numbers say which of the three is the
brain and the layout question is answered either way.

## Out of scope

The pair (comes down and stays down for this), task 27's Part D on the
pair, YaRN and the 500k context, any tuning of the recipe beyond MTP,
CTX and GPU_MEM, and the terrain map.
