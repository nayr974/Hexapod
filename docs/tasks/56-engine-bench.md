# Task 56: one bench across the engine options, so the choice is measured

**Box:** gx10-1 (every arm; gx10-2 stands by only if an image transfer
is needed). **Depends on:** task 55 through arm 2 (results 55 Parts B
to F). **Results:** `docs/results/56-engine-bench.md`, raw under
`bench/56/gx10-1/`. Written 2026-09-21 06:55Z on Ryan's words: "why don't we
benchmark the different options instead of relying on my fuzzy
judgement?"

## The arms

Four engines, each booted on its own recorded argv, each measured by
the same harness in the same order, each torn down after its bench.
The way back at every step is the arm before it; all checkpoints and
both images are already on gx10-1's disk.

| arm | image | checkpoint | argv |
|---|---|---|---|
| D | recipe `spark-exl3-qwen3.8-flash-next:local` | nvidia NVFP4 @2061e0b0 | arm 2's (0.75, MTP off, kv auto, priority, 8192, 131072) |
| B | vendor `qwen38-flash-dgx:video-embeds-2` | nvidia NVFP4 @2061e0b0 | the old engine's live argv (deploy/qwen38-flash-recreate.sh) with only the model path changed; an untested boot, and a boot that fails is a result |
| A | vendor `qwen38-flash-dgx:video-embeds-2` | RadixArk NVFP4 fp8hybrid | the old engine's live argv, unchanged: the baseline |
| C | recipe | EXL3 K4.25 @73a050c2 | boot 8's (0.75 in place of 0.8, priority added, else as boot 8) |

Order D, B, A, C: D is live now, B and A share the vendor image, C
closes on the EXL3 checkpoint. Each boot is one announced outage;
the brain's `BRAIN_PREFIX_BLOCK` follows each engine's printed block
with a brain restart at the gate before that arm's bench, and the
argv diff against the previous arm is taken as a diff and quoted.
Arm B's disk: the nvidia checkpoint is at its arm-2 path; the vendor
image reads the same directory.

## The harness, identical on every arm

Direct to 127.0.0.1:18300, bench session, the keep rule of CLAUDE.md
(per-request counter deltas of exactly 1; rows that absorbed a
background request kept in the raw file and excluded from the
table, the count stated). The box's own load (Running/Waiting from
the engine's windows, MemAvailable, pressure) sampled beside every
row. Perception and SEV run as they do in production on every arm, so
the ambient traffic is the same population on each; nothing is paused.

1. **Prefill rate.** A fixed synthetic prefix P of 16,000 tokens,
   sealed by one completed request; then requests with exactly 500,
   2,000 and 8,000 uncached tokens appended (built to the token from
   the engine's own tokenizer, verified by `prompt_tokens` and
   `cached_tokens` on the response), max_tokens 1, n=6 each; TTFT and
   tokens per second of the uncached part, p50 and worst.
2. **The turn shape.** After a completed warm of P, the brain's own
   two-request pair as `_body` builds it (request 1: 40 tokens,
   `thinking_token_budget` 21, aborted at its first clause; request
   2: `continue_final_message`, max_tokens 512) with 500 uncached
   tokens, n=6; request 1's TTFT is the column Ryan waits on.
3. **Decode.** One fixed long-answer prompt after P, max_tokens 256,
   single stream, n=6; tokens per second from the stream's own
   stamps, p50.
4. **Under the flood.** Items 1 (2,000 only) and 3 repeated while
   the bench's own describe load runs beside them (results 52's clip
   shape at SEV's 7 s cadence, from the bench, never through
   perception's live session), n=6, the load's rows kept and
   reported; the delta against the quiet rows is the cost of the
   ambient traffic on that engine.
5. **The brain's own path.** Ten turns of a fixed text script
   through the brain's text session (never the Pi's voice session),
   the results 46 chain per turn from the ledger (eos→first token,
   first token→attach, attach→first clause, first clause→first
   audio), so the per-leg table of results 55 D7 has a measured row
   per arm on the same joins.
6. **Answers, for Ryan's reading only.** The ten turns' replies and
   the decode prompt's answer saved verbatim per arm under bench/56;
   no metric.

## What the file says

One table, arms as columns, rows: prefill tok/s at 500 / 2,000 /
8,000; request 1 TTFT (turn shape); decode tok/s quiet and under the
flood; eos→first clause p50 and worst on the brain's path; KV pool
tokens and concurrency from the boot line; block; MemAvailable at
serve. Every cell with n and its worst. The engine's start line,
image id, checkpoint revision, argv and the brain's block pin per
arm. No recommendation in the file; the numbers, and the one
sentence per arm on what it could not measure.

## Rules

CLAUDE.md's, all: the outage announced when taken; a boot that
loops or fails is a result; the argv from a dry run diffed against
the last live container; the quiet gate as reworded; the bulk read
of an image by the throwaway pattern only if needed; nothing through
the robot's voice session; one line per push. After arm C's push,
both boxes stand down and the engine stays on arm C's configuration
until Ryan chooses from the table.
