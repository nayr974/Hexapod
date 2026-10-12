# Task 157: bench d3-flash as the robot's decision model (gx10-2, after 156 (b))

**Box:** gx10-2. **Written:** 2026-10-12 by the planning session on Ryan's
pointer. **Results:** `docs/results/157-d3-flash-decision-bench.md`.
**Order:** after 156 (b) is on origin and gx10-1 has been told; before 152.

## Ryan's words (2026-10-12, verbatim)

> "would this decision model be useful to us https://huggingface.co/vllm-sr/d3
> and where and how?" ... "there is a full suite of sizes, one step down is a 9B
> model vs 27: https://huggingface.co/vllm-sr/d3-flash. Quantizations are
> available in GGUF format currently"

## What it is, read from the cards on 2026-10-12 (verify before use)

`vllm-sr/d3-flash`: 8.39B parameters including a 0.46B vision encoder, built on
Qwen3.5-9B, Apache-2.0. It takes a `state` (text or JSON, optionally images or
video) and a list of `questions` (choice, yes/no, score) and returns a
PROBABILITY per option in one forward pass. It does not generate text. Card
figures on an MI325X: text 19.1 ms median, image 149.4 ms, 10 s video 407.6 ms.
Jev Decision Index 59.0 (the 27B `d3` 64.7, the 5B `d3-mini` 54.2).

GGUF: `ggml-org/vllm-d3-flash-GGUF` (Q4_K_M 6.6 GB, Q8_0 9.53 GB, BF16 17.9 GB)
and `Livesport/d3-flash-GGUF` (Q8_0 8.87 GiB, KL 0.000193 against bf16; its
card is the fuller one). Served by `llama-server` from a build carrying
llama.cpp PR 30383 (`/v1/systemone`). Three properties the GGUF route has that
the brief is built around: (1) NO vision: no mmproj is published, so the GGUF
is TEXT ONLY; (2) NON-CAUSAL attention, so no prefix cache, every question a
full pass, and `-b`/`-ub` must cover the whole prompt (chunked prefill cuts the
bidirectional window); (3) llama.cpp mmaps weights and has no vLLM-style
profile/compile transient, which is why this bench may run beside the live
speech stack where task 99's 27B could not (the 42.4 GiB host phase, results
99 Part A and 58:543).

## Why we care (the structure, not the checkpoint)

Every closed decision the brain makes today is a generative model asked for
JSON and then parsed, and the record shows the cost of that shape: the gist's
`interruptible` agreed with itself 3 of 19 times on byte-identical frames
(results 132); 138's interpretation `kind` passed its 17-of-20 rule with 14
pairs both `unclear` (results 138, table rows 1 and 2); SEV's event
classification and the intent gate have the same shape. A probability head
over a fixed question set is a different STRUCTURE (Ryan's rule that we measure
structure, not checkpoints, applies in its favour): deterministic on identical
input, calibrated, one pass, no parser. Whether it is also RIGHT on our
questions is what this bench measures.

## Memory rule (read before any process starts)

The speech box wedged on 2026-09-24 under a 27B stand-in (results 99 Part A;
CLAUDE.md's model-load rule). This bench runs ONLY under the task 99/102
watchdog shape: a detached `--user` unit that kills the bench process BY PID
when MemAvailable falls under a stated floor or pressure_some_avg10 rises above
a stated line, floor and line printed at launch; the 1 Hz sampler running
across the whole run. Q8_0 first (about 10 GB of weights plus context
buffers); BF16 only if Q8_0's agreement with the card's figures is in doubt.
Read MemAvailable before the launch and state the headroom in the results.
llama.cpp is a NEW RUNTIME on this box: build it from a pinned tag that carries
PR 30383 into `~/build/llama.cpp-d3/` (record tag, commit, cmake flags, CUDA
arch), never into the system or the live venv; the bench server binds
`127.0.0.1` on a port nothing else uses (it has no consumer on another box
yet). Nothing is installed as a unit; nothing in `deploy/` changes.

## Steps

1. Build and dry-run. `llama-server` on Q8_0 with the Livesport card's flags
   (`-c 8192 -b 8192 -ub 8192 -np 1 -fa on -ngl 99`); one `/v1/systemone`
   request with a choice, a yes/no and a score question; print the raw
   response so the SHAPE is on the record (the cards omit it). Record load
   time, resident memory (RSS and the device figure the box exposes), and the
   1 Hz sampler's MemAvailable across the load.
2. Determinism arm, first and cheapest: 20 identical requests (the same
   `state`, the same questions). Expected: 20 of 20 identical probabilities.
   Anything else is a finding that stops the bench until explained (a sampling
   path, a batching artefact).
3. Latency arm on the GB10: 50 text requests at three prompt lengths (about
   200, 800 and 2,000 tokens, the sizes the gist prose, a transcript window and
   a scene JSON would be), p50 and p95, beside the box's own 1 Hz record so
   load on the speech stack is visible. The card's 19 ms is another GPU; ours
   is the number.
4. Accuracy arms, text only, on fixtures the repo already holds (Ryan's own
   turns stay in the brain's store on gx10-1 and are not copied; synthetic and
   test fixtures are the population here, named by file):
   a. 138's interpretation kind: the test fixtures that drive `l4`'s kinds,
      posed as a choice question over the kind vocabulary; score against the
      fixture's expected kind; also the fraction answered `unclear` beside
      138's 76 percent.
   b. The addressed-to-the-robot question from the binder's fixtures
      (`brain/src/brain/turn/binder.py` and its tests), as a yes/no.
   c. SEV's event vocabulary from a sample of recorded gist prose if a
      labelled set exists in `bench/` (name it); if none exists, say so and
      skip, do not invent labels.
   Each arm reports n, the agreement with the fixture labels, and the
   probability margin on the wrong answers (a wrong answer at 0.51 and one at
   0.95 are different findings).
5. Stop the server, confirm by PID and cgroup, confirm the speech endpoints
   still answer (401/200/404/404 as results 147 recorded), and that
   MemAvailable returned to within 1 GiB of the pre-launch read.

## Not in this task

Deploying anything. Wiring d3 into the brain, perception or the social layer.
The vision arm (needs the transformers route, BF16 17.9 GB plus
`flash-linear-attention`, a different memory question; a follow-up brief if
the text arms earn it). The 27B `d3` (26B BF16, no quant yet, does not fit
beside Tier B). Touching Tier B, TTS or STT. Any request to the robot's live
session.

## Done

Results 157 with: the build record; the raw response shape; determinism 20 of
20 or the finding; the latency table with the 1 Hz record beside it; each
accuracy arm's n, agreement and margins, or its named skip; memory before,
peak and after; and one paragraph for Ryan in plain words answering "where
and how": which of our decisions it could take over today (text), which need
the vision route, and what it would cost the speech box to run permanently.
One report at done.
