# Task 285 step 5: the thresholds, written before any arm ran

Written on gx10-2 at **2026-10-26T01:47:24Z** (`date -u`, this box's clock,
in the same call as the sentence). At this instant **no Granite number from
this task exists**: the engine has not been started under task 285, no arm
has been posted to, and the only Granite figures in hand are results 279's,
which are a year-zero baseline this task must reproduce before it may claim a
lever moved anything.

What outcome knowledge exists and could bias these numbers, disclosed because
it exists: results 279 section 3.1 (granite p50 228.2 ms, p95 290.1 ms on the
ten clips of `bench/103/gx10-2/B4-index.json`), 3.3 (the length ladder, 875.7
ms at 187 characters), 4.1 (granite WER 0.0250 against parakeet's 0.0679) and
4.3 (the four known misrecognitions). Nothing about `--quantization fp8`, the
hub census for a W4A16 checkpoint, the CUDA-graph capture line or the
keep-warm effect is known yet.

## The arms

| arm | what changes against the stock 279 recipe |
|---|---|
| **S** stock | nothing: `serve_granite.sh`'s argv, GMU 0.12, `--max-model-len 4096` |
| **F** fp8 | `--quantization fp8` added (online, no new checkpoint) — lever (a) |
| **B** W4A16 | a hub checkpoint, if the census finds one — lever (b) |
| **C** graphs | not an arm: read off each arm's boot log — lever (c) |
| **E** keep-warm | not a serving change: an idle-gap ladder on the shipping arm — lever (e) |

Lever (d) — a `max_tokens` cap derived from the audio duration — is
**WITHDRAWN** by Ryan (2026-10-25 19:56Z: "I don't want the output capped on
length but the other items are worth looking at") and no arm here caps the
output.

## The thresholds

**C1 — the harness reproduces.** Parakeet re-measured on the ten clips must
land within **±5 ms** of results 279's p95 of 14.6 ms, and arm S's p50 within
**±15%** of 279's 228.2 ms. If C1 fails, every other number in this task is a
harness difference and no lever claim is published.

**C2 — the length ladder reproduces.** Arm S's median at the 187-character
rung must land within **±15%** of 279's 875.7 ms.

**W1 — the shipping gate, from the brief.** An arm may ship only if its
overall WER on the ten clips is **≤ 0.0679** (parakeet's, results 279 4.1).
Written as `≤`, not `<`: the brief's words are "no worse than".

**W2 — a quantised decoder is suspected first.** If arm F's WER exceeds
0.0250 (arm S's expected value) by more than **0.0100** absolute, the arm is
reported as an accuracy regression even if W1 still passes.

**S1 — a lever counts only if it moves the rung that matters.** An arm beats
stock only if its **median at the 187-character rung** is lower than arm S's
by more than the **sum of the two arms' own spreads** (max − min over the 5
repeats at that rung). A 20 ms win inside a 40 ms spread is not a win.

**S2 — the bandwidth hypothesis.** `ms per output token` is reported per arm,
the token count taken from the **engine's own `/tokenize`**, never counted in
the client. 279's reading is that latency tracks output characters (r 0.83)
because each decode step is bound by weight bandwidth; a lever that cuts
weight bytes (F, B) should cut ms/token, and one that does not is refuted.

**E1 — keep-warm is pursued only if the effect is real.** The idle ladder
(0.15 s, 5 s, 30 s, 60 s, 120 s between requests, one clip, 5 repeats each)
must show the 120 s median **at least 50 ms above** the 0.15 s median before
a keep-warm request is proposed. 279 3.2 saw 58 ms between leading and
following a parakeet call, which is an ordering effect and not yet evidence
of cooling.

**D1 — the deadline this task ships under is 1000 ms** (Ryan, 2026-10-25
19:39Z: "lets up that to a second of latency"), so each arm's table names how
many of the ten clips and which length rungs sit over **1000 ms**, not over
250 ms. The 250 ms column is kept beside it only because it is the value the
brain runs with until Ryan writes the env line.

## What is not measured here

Cross-box latency. Every figure is taken from a client on gx10-2, as 279's
were, so it is a **lower bound** on what the brain on gx10-1 pays; the two
arms are comparable to each other and to 279, and neither carries the LAN
hop.
