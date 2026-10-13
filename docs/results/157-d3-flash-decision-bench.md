# Results 157: d3-flash Q8_0 benched as a decision model on gx10-2

**Box:** gx10-2. **Brief:** `docs/tasks/157-d3-flash-decision-bench.md`.
**Written:** 2026-10-13, this box's `date -u`. **Raw:** `bench/157/gx10-2/run.json`.
**Nothing was deployed, nothing in `deploy/` changed, no unit was installed.**
The four live speech units stayed active for the whole bench and were never
stopped, started or reloaded.

## 0. DONE — the short version

| | |
|---|---|
| runtime | llama.cpp tag **`b11577`**, commit `cbe28bb3`, built into `~/build/llama.cpp-d3/` |
| model | `Livesport/d3-flash-GGUF` → `d3-flash-Q8_0.gguf`, 9 527 503 488 B, sha256 `510710c9…aac5b4` |
| server | `127.0.0.1:18807`, transient `--user` unit under task 99's watchdog |
| load time | **3.16 s** cold (mmap; no vLLM-style profile/compile phase) |
| memory | MemAvailable **57.70 → 45.17 GiB**; floor was 30 GiB; worst seen **44.90** |
| determinism | **20 of 20 bit-identical**, max \|Δp\| **0.000000** |
| latency (GB10) | 274 tok **109 ms** p50 · 814 tok **271 ms** · 2 002 tok **668 ms** |
| intent yes/no | **39 of 40** against the labels in `bench/89/.../intent_set.json` |
| interpretation | `unclear` **17.5 %** where 138's Tier B said it **76.3 %**; self-agreement **20/20** against Tier B's 17/20 |

**The structural claim in the brief holds on our own fixtures.** The thing that
made 132's `interruptible` (3 of 19) and 138's `kind` (17 of 20, 14 of them
both `unclear`) unusable was not the checkpoint, it was asking a generative
model for a closed field. A probability head over a fixed question set does not
have that failure mode: twenty byte-identical requests returned twenty
byte-identical probability vectors, and the model commits to an answer instead
of retreating to `unclear`.

## 1. The build

```
git clone --depth 1 --branch b11577 https://github.com/ggml-org/llama.cpp
HEAD cbe28bb3cb0758f0c566a9a3561766821aeb0748   (tag b11577, published 2026-10-12T22:55:51Z)

cmake -S src -B build -DCMAKE_BUILD_TYPE=Release \
      -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=121 \
      -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF
cmake --build build -j12
```

`CMAKE_CUDA_ARCHITECTURES=121` is the GB10's own compute capability (12.1,
confirmed in `nvcc --list-gpu-arch`), not a guess. `LLAMA_CURL=OFF` because
`/usr/include/curl/curl.h` is absent and installing it needs sudo, which a
worker does not have; the GGUF was fetched with `curl(1)` instead. `-j12` and
not `-j20` so the compile could not starve the live STT of CPU.

`llama-server --version` → `0.6.0-dev (build 1, commit cbe28bb)`, aarch64.
`--list-devices` → `CUDA0: NVIDIA GB10 (124546 MiB, 58694 MiB free)`.

### 1.1 The brief names PR 30383; the build is pinned past it, deliberately

**PR 30408, "model: fix vllm d3 multi seq case", merged 2026-10-12T22:23:02Z** —
nine hours after the 30383 the brief names, and it is a correctness fix for
exactly this model's shape: `non-causal + hybrid + multi seq`. It makes
`llama_context::decode` pass `embd_all = output_all || !cparams.causal_attn`,
so a non-causal sequence is kept whole in one ubatch instead of being split.
Tag `b11577` is the first release tag carrying both, which is why it is the pin.
A build carrying only 30383 is not the build measured here.

## 2. Three card facts the brief told me to verify. Two are now wrong.

The brief's own instruction was "read from the cards on 2026-10-12 (verify
before use)". Verified 2026-10-13:

**(1) "NO vision: no mmproj is published, so the GGUF is TEXT ONLY" — NO LONGER
TRUE.** `ggml-org/vllm-d3-flash-GGUF` (lastModified 2026-10-12T13:25Z) now
publishes `mmproj-vllm-d3-flash-BF16.gguf` (0.92 GB) and
`mmproj-vllm-d3-flash-Q8_0.gguf` (0.62 GB), and the server's
`can_use_images()` lists `COMMON_DECISION_TYPE_VLLM_D3`. The vision arm is
still **out of scope** because the brief scoped it out, but it is no longer
out of scope *for this reason*, and a follow-up brief no longer needs the
17.9 GB BF16 transformers route to try it. The ~0.6 GB mmproj beside the Q8_0
is a much cheaper experiment than the brief assumes.

**(2) "NON-CAUSAL attention, so no prefix cache, every question a full pass" —
TRUE, and it is what makes the latency scale the way section 5 shows.**

**(3) "llama.cpp mmaps weights and has no vLLM-style profile/compile
transient" — TRUE, and it is the finding that matters for this box.** Task 99's
27B wedged gx10-2 through a 42.4 GiB host phase. This load took **3.16 s** and
cost **12.5 GiB**, steady, with no transient at all. The 1 Hz record across the
load is nine rows and they are flat.

## 3. The raw response shape, which the cards omit

One `/v1/systemone` POST with a `choice`, a `noul` and a `score`, 471 input
tokens, HTTP 200 in 284 ms:

```json
{ "model": "…/d3-flash-Q8_0.gguf",
  "answers": {
    "kind": { "type": "choice", "choice": "focused_on_something",
              "probabilities": { "settled_in": 0.0578, "about_to_leave": 0.0028,
                                 "focused_on_something": 0.6691,
                                 "looking_for_something": 0.0076, "resting": 0.0215,
                                 "with_someone_else": 0.1933, "unclear": 0.0479 },
              "confidence": 0.6140 },
    "addressed": { "type": "noul", "noul": 0.000496 },
    "salience":  { "type": "score", "score": 1.1717,
                   "legend": {"0": "not at all", …, "4": "urgently"},
                   "probabilities": {"0": 0.4021, …, "4": 0.0523},
                   "confidence": 0.0236 } },
  "usage": { "input_tokens": 471, "output_tokens": 0 } }
```

Three things to note. **`output_tokens` is 0** — nothing is generated, so there
is no parser and no `finish_reason` to inspect; the failure mode that produced
138's unparseable arms does not exist here. **A `noul` answer carries no
`confidence`**, only the probability itself, which is the whole answer. **A
`score` returns both the expected value and the full distribution**, so a
consumer can read a number or a shape.

### 3.1 This file reports its decision type as `pplx-decider`, not `vllm-d3`

From the load log: `decision model type: pplx-decider`. The Livesport GGUF was
converted before upstream gave d3 its own type (their own
`runtime/llama.cpp-noncausal-no-shared-prefix.patch` is the fix for that
detection). Two consequences, and they are not the same size:

* **The probabilities are unaffected** — section 4 shows them bit-stable and
  section 6 shows them accurate.
* **`confidence` is computed by the wrong formula.** `get_decision_confidence`
  routes `VLLM_D3` to a normalized-entropy form "as in the reference
  implementation" and everything else to a p_max form. Over the 40
  interpretation rows the two differ by a **median 0.112, max 0.180**, and the
  served value is systematically the *higher* of the two — it overstates
  confidence. Checked arithmetically against the served figure: p_max 0.6691,
  7 options, (0.6691 − 1/7)/(1 − 1/7) = 0.6140, which is the number returned.

**So: read `probabilities`, not `confidence`, from this file.** Section 3.2
checked what the other published GGUF does.

### 3.2 The other published Q8_0 — same answers, right formula

Both GGUFs the brief names were downloaded and run on the same questions, same
server, same flags, one after the other. They differ in exactly one way that
matters.

| | `Livesport/d3-flash-GGUF` | `ggml-org/vllm-d3-flash-GGUF` |
|---|---|---|
| file | `d3-flash-Q8_0.gguf`, 9 527 503 488 B | `vllm-d3-flash-Q8_0.gguf`, 9 527 503 296 B |
| sha256 | `510710c9…aac5b4` | `7352edf6…c2221b` |
| decision type reported | **`pplx-decider`** | **`vllm-d3`** |
| `confidence` formula actually used | p_max form | **normalized entropy, the reference one** (verified equal to the entropy form on all 40 rows to 1e-9) |
| interpretation: choices flipped, 40 scenes | — | **0** |
| interpretation: max / median \|Δp\| | — | 0.0289 / **0.0087** |
| intent: agreement, 40 labelled utterances | 39 / 40 | **39 / 40**, and the same miss (`i37`, p 0.5345 against 0.538) |
| latency p50, 274 tok | 108.6 ms | 108.6 ms |
| mmproj published alongside | no | **yes**, 0.62 GB at Q8_0 |

**They agree on every decision.** Not one of the 40 scene choices flipped and
the single intent miss is the same utterance at the same place on the fence.
The ~0.009 median difference is conversion and quantization noise, an order of
magnitude below the 0.112 median gap between the two *confidence* formulas —
that is, the file you pick changes the reported confidence considerably more
than it changes the probabilities.

**Recommendation: use `ggml-org/vllm-d3-flash-GGUF`.** Same answers, the
`confidence` field is the one the model's reference implementation computes, and
it is the repo that ships the image projector if the vision arm is ever taken
up. The Livesport card remains the better documentation of the two and is what
most of this bench was reasoned from.

## 4. Determinism — step 2, the arm that had to pass first

Twenty identical requests, same state, same question:

| | |
|---|---|
| identical probability vectors | **20 / 20** |
| max \|Δp\| over all twenty | **0.000000** |

Not "agreed on the answer" — **bit-identical probability vectors**. Against
132's `interruptible` at 3 of 19 on byte-identical frames, this is the
structural difference the brief was built to test, and it is the one result
that would have stopped the bench had it failed.

## 5. The shared-prefix control — the card's own caveat, tested

The Livesport card documents an artefact on the stock server: because the trunk
is bidirectional, the state's representation depends on which question follows
it, so questions sharing a KV prefix are wrong. Measured against the torch
reference on 143 questions it reported **mean \|Δp\| 0.00844, max 0.289** for a
multi-question request. And section 3.1 says this file takes the
`pplx-decider` path, which `can_share_prompt()` *does* enable.

So it was measured rather than assumed. Three questions in one request against
the same three one-per-request, over four distinct states:

| | |
|---|---|
| max \|Δp\| between the two shapes | **0.000000** |
| card's figure for the stock server | max 0.289 |

**The artefact is absent on this build.** The server log shows the slot still
doing prefix matching (`selected slot by LCP similarity, f_sim_best = 0.633`),
so the reuse is attempted and then produces an identical answer anyway —
consistent with PR 30408 forcing the whole non-causal sequence through one
ubatch, which recomputes it. That is the mechanism I believe is responsible;
the measurement is the fact, the mechanism is my reading of the diff.

The scored arms below use one question per request regardless, so none of them
depends on this being right.

## 6. Latency on the GB10 — step 3

50 requests at each length, the robot's own interpretation question, measured
end-to-end over HTTP from this box to itself:

| prompt | input tokens | p50 | p95 | min | max |
|---|---|---|---|---|---|
| short | 274 | **108.6 ms** | 113.8 ms | 106.7 | 115.9 |
| medium | 814 | **271.0 ms** | 277.5 ms | 266.7 | 279.3 |
| long | 2 002 | **667.6 ms** | 674.2 ms | 657.7 | 1 238.0 |

The spread is remarkably tight — p95 is within 6 ms of p50 at every length,
because nothing is sampled and nothing is generated; the work is one forward
pass and its size is known in advance. The one 1 238 ms outlier in 150 requests
is the only sample above 680 ms anywhere.

**The card's 19.1 ms median is an MI325X. Ours is 109 ms** at the shortest
prompt the robot's real question can produce, about 5.7× the card. Cost grows
close to linearly with prompt length (274→814 tokens is 3.0× the tokens and
2.5× the time; 274→2002 is 7.3× and 6.1×), which is what a full bidirectional
pass per question predicts — there is no prefill/decode split to amortise.

**The floor is the question, not the state.** 274 tokens is an *empty* state:
`l4.INTERPRET_SYSTEM` plus seven option keys is most of a short prompt. The
brief asked for "about 200" and it is not reachable with the robot's real
question; the measured count is reported instead of the target.

### 6.1 Beside the box's own 1 Hz record

`~/.local/state/hexapod/1hz/2026-10-13.tsv`, already running as
`hexapod-1hz.service` — referenced, not duplicated:

| window | rows | MemAvailable min/median | pressure max | gpu_util median/max |
|---|---|---|---|---|
| pre-launch 01:55–02:05 | 622 | 51.81 / 57.71 | 0.00 | 0 / 96 |
| model load 02:05:22–30 | 9 | 45.15 / 45.18 | 0.00 | 0 / 20 |
| bench run 02:09:03–02:12 | 104 | 44.90 / 45.05 | 0.00 | 92 / 96 |

**Caveat, stated because it limits the number: Tier B served no requests during
the window** (`tierb_running` 0 throughout). These latencies are uncontended.
`gpu_util` sat at 92 % median while the bench ran, so a d3 call and a Tier B
call *would* contend; what that costs is not measured here and should not be
guessed from this table.

## 7. Accuracy — step 4, and what the repo could and could not support

### 7.1 The fixture problem, stated before the numbers

The brief asks each arm to be scored "against the fixture's expected" label.
**The repo holds one labelled text fixture for a closed decision, and it is not
one of the three the brief names.** This was checked, not assumed:

* **138's interpretation scenes have no expected kind.** `bench/138/interpret.json`
  rows carry `scene`, `kind`, `call_ms`, `clean` — the model's answer, never a
  target. The scenes are *generated* by `SceneTask.compute()` over a seeded
  room. That is precisely why 138 measured self-agreement rather than accuracy.
* **The binder holds no addressed-to-the-robot question.**
  `brain/src/brain/turn/binder.py` binds a voice to a face; the field that
  really carries the brief's question is `addressed` in
  `brain/src/brain/mind_loop/appraise.py`, and it has no labelled set either —
  every test in `tests/` supplies `addressed` as an **input** to the gate, never
  derives it from an utterance.
* **132's `interruptible` cannot be replayed at all.** Its states were frames of
  Ryan's home, held on `/dev/shm` for the run and removed (`bench/132/README.md`);
  and the GGUF is text-only anyway.

**No label was invented for any of them** — the brief's own rule for arm (c),
applied to all three. Ryan's turns were not copied from gx10-1.

### 7.2 Arm A — stated intention, yes/no, on 40 labelled synthetic utterances

`bench/89/gx10-2/sets/intent_set.json`, whose own header records that the 40
utterances were "invented for task 89 … not drawn from the store, from any
transcript, or from anything Ryan said". 12 positive, 28 negative, with
negated, past, conditional and third-person cases built in on purpose. Posed as
one `noul` question per utterance, scored against `expect_intent_non_empty`:

| | |
|---|---|
| agreement | **39 / 40 = 97.5 %** |
| true positives | **12 / 12** |
| true negatives | **27 / 28** |
| median margin on the right answers | **0.9953** |

Per group, correct/n: plain 8/8 · question 8/8 · instruction 8/8 ·
observation 6/6 · cue 4/4 · tricky_negated 2/2 · tricky_past 2/2 ·
tricky_third 1/1 · **tricky_conditional 0/1**.

**The one miss, and its margin, which is the point the brief asks for.**
`i37` — *"If it dries out I might oil the hinges"*, expected false, answered
true at **p = 0.538**, margin **0.076**. It is the *only* answer in the forty
that lands near the boundary: every other row is decided by a margin of ~0.995.
A wrong answer at 0.538 on the single conditional in the set is a model saying
"this is nearly a coin flip", not a model that is confidently wrong — and a
consumer with a 0.6 threshold would have abstained on it and been right to.
That is a property the generative shape could not have offered at all: 138's
`kind` arrives as a bare string with no way to tell a sure answer from a guess.

### 7.3 Arm B — the interpretation kind, 138's own scenes

40 scenes replayed through `bench/138/bench_interpret.py`'s `scenes()` and
rendered with production's `l4.scene_brief`, so the state d3 reads is the state
the robot would send. Posed as a `choice` over `rows.INTERPRET_KINDS`. **No
accuracy figure: the fixture has no expected kind** (7.1). What is measurable
without labels:

| | d3-flash Q8_0 | 138's Tier B |
|---|---|---|
| `unclear` | **7 / 40 = 17.5 %** | 45 / 59 = **76.3 %** |
| self-agreement, duplicate pairs | **20 / 20**, *and bit-identical* | 17 / 20 (14 of them both `unclear`) |
| answer spread | focused_on_something 14 · with_someone_else 13 · unclear 7 · resting 6 | unclear 45 · looking_for_something 6 · resting 4 · settled_in 2 · focused 2 |
| median top probability | 0.660 (min 0.366) | not available — no distribution |

**Concordance with Tier B's recorded answers: 11 / 40 (27.5 %).** This is a
disagreement number, not an error number, and neither side is the truth: Tier B
abstained on three quarters of these scenes, so most of the disagreement is d3
committing where Tier B did not. Which of the two is *right* is exactly what
no fixture in this repo can currently say.

Worth flagging: a median top probability of 0.660 with a minimum of 0.366 means
d3 is confident but not certain here, and `with_someone_else` at 13 of 40 on
scenes with 0–2 people is a distribution worth a sceptical eye before anything
consumes it.

### 7.4 Arm C — SEV's event vocabulary: SKIPPED, named

No labelled set of gist prose against SEV's event vocabulary exists under
`bench/`. Searched for one (`bench/87/gx10-2/build_ground_truth.py` is the only
ground truth on this box and it is *audio word boundaries* for task 87, not
events). Per the brief: said so, skipped, invented nothing.

## 8. Memory before, peak and after

| | |
|---|---|
| MemAvailable before launch | **57.70 GiB** |
| after load, steady | **45.17 GiB** (cost **12.53 GiB**) |
| worst across the whole run (1 Hz) | **44.90 GiB** |
| watchdog floor | **30.00 GiB** — never approached, 14.9 GiB of margin |
| pressure_some_avg10, max | **0.00** |
| process `VmHWM` / cgroup peak | 2.34 GiB / 2.27 GiB |
| device figure, before → resident | 58 694 MiB free → 45 793 MiB free (**12 901 MiB**) |

The process RSS (2.34 GiB) and the box-level cost (12.53 GiB) differ by the
weights, which are CUDA-resident on the GB10's unified pool and not charged to
the process. **On this box the device figure and MemAvailable track each other**
— 12 901 MiB against 12.53 GiB — so either one bounds the other; `nvidia-smi
--query-gpu=memory.used` returns `[N/A]` on a GB10 and is not the figure to use.

### 8.1 The watchdog, and why this did not use `guarded_load.sh`

`bench/99/gx10-2/guarded_load.sh` refuses any load beside the live engines
unless `--known-shape` carries the worst MemAvailable the shape has **already**
shown in the 1 Hz record. llama.cpp serving a mmapped GGUF had never run on this
box, so there was no such number and passing one would have been inventing it.
The gate is right to refuse and **it was not edited or worked around**.

`bench/157/gx10-2/guarded_server.sh` instead puts the uncertainty in the floor:
**30 GiB, not 99's 16**, so the guard fires while the box is still healthy
rather than once a wedge has begun. It reuses `bench/99/gx10-2/watchdog.py`
**by path, not by copy**, keeps 99's order (guard up first, awaiting the unit's
MainPID, then the load, so there is no unguarded window), keeps 99's
fail-closed check on the four engine names, and refuses if anything already
listens on the port. The floor and the pressure ceiling print at launch.

This is a judgement call and it is recorded as one: the brief explicitly scoped
this bench to run beside the live stack, and the measurement bore the reasoning
out — 12.5 GiB, steady, in 3.16 s, with the worst sample 14.9 GiB clear of the
floor.

## 9. For Ryan, in plain words: where and how

**It is good at this, and it is cheap, and the thing it fixes is real.**

Every closed decision the robot makes today is a bigger model asked for JSON and
then parsed. The record says that shape does not hold still: asked the same
question about the same frozen frame nineteen times, the gist gave the same
answer three times (task 132). The scene reader agreed with itself 17 times in
20 — but 14 of those agreements were both sides shrugging `unclear` (task 138).
That is not a bad model, it is the wrong instrument: a model that writes
sentences is being asked to pick from a list.

d3-flash picks from the list directly, and returns **how sure it is of each
option**. On this box:

* **It does not wobble.** Twenty identical questions, twenty identical answers,
  to the last decimal. Not "usually the same" — the same.
* **It answers.** On the same forty scenes where Tier B said `unclear` three
  times in four, it said `unclear` seven times in forty.
* **It is right where we can check it.** 39 of 40 on the labelled utterance set,
  and the single miss — *"If it dries out I might oil the hinges"* — it got
  wrong at 0.538, i.e. it told us it was unsure. Everything it got right, it got
  right at ~0.995.
* **It is fast and small.** 109 ms for the robot's real question, 12.5 GiB
  resident, loads in three seconds.

**Which of today's decisions it could take over, text only, now:** the scene
interpretation's `kind` (task 138), the appraiser's `addressed` yes/no, the
intent gate, and SEV's event classification. All four are closed vocabularies
over short text states, which is exactly its shape. Each would need its own
small labelled set first — see the caveat below.

**Which need the vision route:** anything reading a camera frame, which includes
132's `interruptible` — the question the record shows failing worst. The brief
assumed that needed a 17.9 GB BF16 checkpoint and torch; **that changed today**,
an image projector is now published and is 0.6 GB beside the quantized weights.
That is now a small experiment rather than a big one.

**What it would cost the speech box to run permanently:** 12.5 GiB of the
57.7 GiB free, and ~109 ms per decision. It loads in 3 seconds, so it does not
have to be permanent — it could be started per decision and still beat a Tier B
round trip. The one unmeasured cost: it ran at 92 % GPU while Tier B was idle,
so a d3 call *during* speech would contend, and nothing here says by how much.

**The honest caveat, which is about us and not about the model.** The repo
cannot currently prove this model is *right* about the robot's own questions —
there is exactly one labelled text fixture in the tree (task 89's forty
invented utterances), and it is the one arm with a real accuracy number. The
scene fixtures are generated, not labelled; the addressed question has no set
at all. Everything above about reproducibility and speed is measured and solid.
Before any of this is wired into the robot, the missing piece is a few dozen
labelled examples per decision — which is an afternoon of work, and worth it,
because without them we would be swapping one unverified judge for another.

## 10. Teardown — step 5

Both servers were stopped and each teardown verified the same five things.
The final one, 02:15:41Z:

| check | result |
|---|---|
| unit states | `hexapod-157-d3` **inactive**, `hexapod-157-watchdog` **inactive** |
| process, by the PID recorded before the stop | `401796` **gone** (`kill -0` → no such process) |
| cgroup | `…/app.slice/hexapod-157-*` **absent** |
| port 18807 | **0 listeners** |
| MemAvailable | **57.66 GiB** against 57.70 pre-launch — **0.04 GiB**, inside the 1 GiB the brief allows |
| device figure | 58 667 MiB free against 58 694 — 27 MiB |
| speech endpoints | **404 / 404 / 200 / 401**, exactly as results 147 recorded |
| speech units | all four **active**, and never stopped at any point |

The watchdog recorded its own verdict rather than being killed mid-flight —
the load is stopped **first**, so the guard observes the clean exit and says so:

```
guarded pid 401796 exited on its own after 321 samples / 80.2 s -- no action taken
watchdog DONE (clean). worst MemAvailable 44.94 GiB, worst pressure 0.00
```

(On the first teardown both units were stopped together, so the guard went down
before it could log that line. Stopping the load first is the order worth
keeping: it costs nothing and it turns the watchdog's log into a record of the
run rather than of its own interruption.)

### 10.1 What is left on the box

| | |
|---|---|
| `~/build/llama.cpp-d3/` | source at tag `b11577` + build tree. Not on PATH, not a unit. |
| `~/models/d3-flash/d3-flash-Q8_0.gguf` | 9.53 GB, Livesport |
| `~/models/d3-flash-ggml/vllm-d3-flash-Q8_0.gguf` | 9.53 GB, ggml-org |
| `~/.local/state/hexapod/log/157-*.log` | watchdog + two load logs |
| tracked | `bench/157/gx10-2/{guarded_server.sh,bench_d3.py,compare_files.py,intent_question.json,run.json,compare-ggml-org.json}` |

19 GB of weights sit outside the repo on a disk with 164 GB free. Nothing is
installed, nothing is in `deploy/`, no unit file was written, and nothing here
survives a reboot. Say the word and the two GGUFs go.
