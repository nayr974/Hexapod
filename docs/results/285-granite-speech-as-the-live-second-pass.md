# 285 results: Granite Speech as the live second pass

gx10-2, 2026-10-26. The engine is up, the client change is in the tree, and
**nothing is live**: the brain on gx10-1 still dials Parakeet on :18804 and
will until Ryan writes three lines in `~/.config/hexapod/brain.env`. Those
three lines are named in part 6 and they are the only thing this task is
waiting on.

**Live units untouched, checked and not presumed**, at the start and at the
close: `stt-nemo-speech` (:18801) active, `stt-second-pass` (:18804) active,
`tts-qwen3-vc` (:8013) active, `tier-b-qwen36-a3b` active, the
`tier-b-qwen36-a3b` and `qwen3-tts-vc` containers both "Up 3 days". No
`brain.env` was read for a value, no unit of theirs was edited, and no turn,
replay or probe went to the robot's live session.

**`docs/architecture/personality.md`: A ROW WAS ADDED UNDER 2.5 AND THE AUDIT
RE-DATED.** The second pass has run on the robot since 2026-10-08 and had no
audit row at all — section 2.5's prose says "speech is transcribed on the
speech box" and the audit said nothing about which model re-reads it. It has
a row now, status LIVE (the faculty is live; the engine swap inside it is
not), and the row states the swap is in the tree, what it measured, and the
three lines it waits on. The audit's `Dated` line names the addition.

---

## 0. The answer in one line

**fp8 Granite is the arm that ships, and it is twice as fast as the recipe
279 measured at no cost in WER to four decimal places.** `--quantization
fp8` takes the ten-clip p50 from 226.9 ms to 122.1 ms, the 187-character
rung — Ryan's p95 turn length — from 878.3 ms to 466.1 ms, and 627
characters from 1,615.8 ms to 907.9 ms, so the **whole measured length
ladder now fits inside the 1,000 ms he set**, where the stock recipe left it
from 309 characters onward. WER on results 103's ten clips is 0.0250 in both
arms, against Parakeet's 0.0679.

---

## 1. Premises, re-read against origin rather than quoted

The brief rests on results 279, which is this box's own file from two days
ago. Each premise was re-measured here rather than carried:

| premise, from 279 | re-measured here | verdict |
|---|---|---|
| granite p50 228.2 ms on the ten clips | **226.9 ms** | reproduces |
| parakeet p95 14.6 ms | **14.8 ms** | reproduces |
| granite 875.7 ms at 187 characters | **878.3 ms** | reproduces |
| granite WER 0.0250, parakeet 0.0679 | **0.0250 / 0.0679** | reproduces |
| load ~154 s, GPU 13,087 MiB | **153 s, 13,719 MiB** | reproduces |
| the keyword field is accepted and discarded | not re-run (281's finding stands; nothing here depends on it) | carried |

Threshold **C1** (the harness reproduces) and **C2** (the ladder
reproduces) therefore **PASS**, which is what lets every fp8 number below be
read as an engine difference rather than a harness difference.

Two premises in the brief's own text were **amended by Ryan in the planning
session after the brief was written**, and this task followed the
amendments:

1. the deadline at publish is **1000 ms, not 500** ("lets up that to a
   second of latency", 2026-10-25 19:39Z);
2. step 5's lever (d), a `max_tokens` cap derived from the audio duration,
   is **withdrawn** ("I don't want the output capped on length but the other
   items are worth looking at", 19:56Z). No arm here caps the output and the
   `max_tokens` default stands.

---

## 2. The unit

`deploy/gx10-2/stt-granite.service`, linked with `systemctl --user link`
(`make units-install` is never run on this box — the units there are
symlinks into `deploy/gx10-2/` and that directory's header forbids it).

### 2.1 Its argv, flag for flag against 279's recipe

`bench/279/gx10-2/serve_granite.sh` is the base. Every difference is
deliberate and named; nothing was dropped silently.

| flag | 279's stand-in | the unit | why it differs |
|---|---|---|---|
| image | `hexapod-vllm-audio:v0.28.0` | same | — |
| `--model` / `--revision` | `ibm-granite/granite-speech-4.1-2b` @ `de575db6` | same | the revision stays pinned |
| `--served-model-name` | `granite-speech-4.1-2b` | same | — |
| `--max-model-len` | 4096 | same | — |
| `--gpu-memory-utilization` | 0.12 | same | the brief says "GMU as 279 ran it" |
| bind | `-p 127.0.0.1:18806:8000` | `--network host` + `--host 192.168.88.3 --port 18806` | **the consumer is the brain on gx10-1, not loopback.** Host networking with vLLM's own `--host` binds ONE address and skips docker-proxy and the nftables chains this box's README warns about; it is `tier-b-qwen36-a3b.service`'s own mechanism, read off that unit rather than invented |
| `--gpus all` | yes | yes | `--runtime nvidia` is not registered on this box (279 1.1) |
| `--ipc` | `host` | `host` | — |
| `--memory` | none | **`40g --memory-swap 40g`** | ADDED. A guard, not a measurement: part 3 measures the host cost at 19.3 GiB, so 40 GiB is a 2.1x ceiling that stops a future `--max-model-len` displacing Tier B. Tier B's own unit caps at 60g |
| `--restart` | `no` (`docker run -d`) | `--rm --restart no`, systemd `Restart=always` | the unit owns the restart, not docker |
| key | `-e VLLM_API_KEY` bare, value from the yaml parser | `-e VLLM_API_KEY` bare, value copied from `$STT_API_KEY` inside the shell | see 2.2 |
| `--quantization` | none | **`fp8`** | ADDED after step 5 measured it: part 5 |

### 2.2 The key, and the one way it could have leaked

**The key the live STT engines use is NOT the `VLLM_API_KEY` in
`speech-box.env`.** That variable is Tier B's. The two STT units serve under
the `api-key:` in `~/.config/hexapod/stt-api-key.yaml`, and the brain sends
that same value to :18804 as `BRAIN_VOICE_SECOND_PASS_KEY` /
`BRAIN_VOICE_STT_KEY`. Asserted by NAME with the non-executing parser
(`bench/82/gx10-2/secrets_read.py`), printing booleans only:

```
STT_API_KEY:         present=True  equals_yaml_api_key=True
BRAIN_VOICE_STT_KEY: present=True  equals_yaml_api_key=True
VLLM_API_KEY:        present=True  equals_yaml_api_key=False   <- Tier B's
```

So the unit takes `STT_API_KEY` and copies it to `VLLM_API_KEY` **inside the
shell**. That mattered more than it looks: **systemd expands `$VAR` in an
`Exec` line itself**, so `ExecStart=/bin/sh -c '... "$STT_API_KEY" ...'`
would have put the key in `/proc/PID/cmdline` before `sh` ever ran. Driven
rather than assumed — a throwaway unit with a fake value printed its own
`cmdline` and the value was in it. Every `$` in the unit is written `$$`, so
systemd passes the literal `$STT_API_KEY` to `sh`, which expands it from the
environment `EnvironmentFile=` gave it.

Verified on the running unit, value never printed:

```
secret VALUE appears in MainPID cmdline: False
VLLM_API_KEY name present in MainPID environ: True
```

The readiness barrier's keyed probe has the same problem and the same shape
of answer: `curl -H "Authorization: Bearer ..."` is an argv, so the header
goes in on **stdin** through `curl -K -`.

### 2.3 The barrier: 401 unkeyed, THEN 200 keyed

`ExecStartPost` polls `/v1/models` unkeyed up to 600 s and refuses to
succeed on anything but 401; only then does it make the keyed call and
require 200. The order is the point — an ASR engine on the LAN that answers
an unauthenticated request is the thing a reader should doubt, so the refusal
is established before anything is allowed to succeed. Its own line, read off
the journal:

```
2026-10-26T01:52:56.909Z  stt-granite: ready on http://192.168.88.3:18806/v1/models -- 401 unkeyed, then 200 keyed
```

Past the barrier the unit fails and `Restart=always` brings it back, which is
task 108's rule for a readiness bound.

### 2.4 The first log line, and that one address

Started 01:50:22Z; first unit log line read before anything was called
started. The engine's own non-default args line is the record of what it
took:

```
non-default args: {'model_tag': 'ibm-granite/granite-speech-4.1-2b',
 'host': '192.168.88.3', 'port': 18806, ..., 'max_model_len': 4096,
 'served_model_name': ['granite-speech-4.1-2b'], 'gpu_memory_utilization': 0.12}
```

and the socket, which is the assertion that matters:

```
LISTEN 0 2048 192.168.88.3:18806 0.0.0.0:*
```

One address. Never `0.0.0.0`, never loopback.

`Application startup complete` at 01:52:55Z — **153 s**, against 279's 154 s.
`init engine (profile, create kv cache, warmup model) took 87.70 s
(compilation: 10.19 s)`.

---

## 3. Memory, before and after, and one number that is worse than 279's

A 1 Hz record ran across the whole task (`bench/279/gx10-2/mem_record.py`,
`~/bench-archive/285/mem-1hz.csv`) and **a PID watchdog ran beside every
load** at a stated floor of 16 GiB MemAvailable — 279 named its absence as a
deviation and this task does not repeat it. It never fired.

|  | before | after (stock) | after (fp8) |
|---|---|---|---|
| MemAvailable | 45,864,080 kB (43.74 GiB) | 25,607,160 kB (**24.42 GiB**) | 26,459,896 kB (25.24 GiB) |
| the engine's GPU, per process | — | **13,719 MiB** | 13,355 MiB |
| host cost (MemAvailable delta) | — | **19.32 GiB** | 18.50 GiB |

Nothing was displaced: `nvidia-smi --query-compute-apps` lists Tier B
(39,862 MiB), both STT engines (1,494 and 1,300 MiB), the decision engine's
two processes and the TTS throughout, with the Granite process added beside
them.

**THE BRIEF'S FLOOR WAS CROSSED, BY 1.2 GiB, AND IT IS REPORTED RATHER THAN
ROUNDED.** The brief carries 279's reading that "MemAvailable never below
25.6 GiB with all four resident". With the stock arm resident it read
**24.42 GiB**. That is not a regression in Granite — its own cost is within
1.7 GiB of 279's — it is that the box is carrying more now than it was on
2026-10-24. 279's figure was an OUTCOME of one afternoon's residency, not a
property of this engine, and quoting it as a floor to clear was the brief's
reading of it rather than 279's claim. The shipped fp8 arm sits at 25.24 GiB,
still under 25.6. The watchdog's floor of 16 GiB is the number that actually
protects the box, and there is 9 GiB of headroom to it.

---

## 4. Step 3: one turn, through production's own code

Not a reproduction of the request — **the request**.
`bench/285/gx10-2/b1_drive.py` loads `second_pass.py` by path (asserting the
file is inside this worktree) and calls `transcribe()` itself, so the
deadline branch, the fail-open branches, the multipart body and the
`SecondPassResult` are the shipped code. 279's harness had to reproduce the
body field for field because the model name was a literal inside `_post`;
task 285 made it a parameter, which is what lets the bench call production
instead of copying it.

```
unkeyed GET http://192.168.88.3:18806/v1/models -> 401
keyed   GET http://192.168.88.3:18806/v1/models -> 200
served model ids: ['granite-speech-4.1-2b']

clip n01 (3.12 s), deadline 1000 ms, model sent granite-speech-4.1-2b
source            second_pass
latency_ms        235.9
streaming_chars   44     second_pass_chars 44     differs False
http_status       null   model_on_result   granite-speech-4.1-2b
transcript 'sortformer tagged two speakers in that turn.'
reference  'Sortformer tagged two speakers in that turn.'
```

`~/bench-archive/285/b1-drive.json`. The brain was not dialled, restarted or
reconfigured.

---

## 5. Step 5: the speed levers, measured

Thresholds were written to `bench/285/gx10-2/THRESHOLDS.md` at
**2026-10-26T01:47:24Z, before any arm ran**, and that file discloses the
outcome knowledge that existed (279's own figures) because that is the only
knowledge that could have biased them.

### 5.1 Lever (a), `--quantization fp8`: it works, and it halves everything

Online fp8, no new checkpoint. The engine picks it up and says so:
`Selected CutlassFP8ScaledMMLinearKernel for Fp8PerTensorOnlineLinearMethod`.

**The ten clips** (`bench/103/gx10-2/B4-index.json`), 10 repeats, interleaved
against the live Parakeet with the lead alternating, n=100 per engine per
arm:

| arm | engine | p50 | p95 | p99 | max | over 250 ms | over 1000 ms | **ms / output token** |
|---|---|---|---|---|---|---|---|---|
| **S** stock | granite | 226.9 | 284.3 | 287.3 | 326.5 | 31/100 | 0/100 | **23.23** |
| **S** stock | parakeet | 10.8 | 14.8 | 16.3 | 64.5 | 0/100 | 0/100 | n/a |
| **F** fp8 | granite | **122.1** | **152.2** | 162.5 | 175.2 | **0/100** | 0/100 | **12.63** |
| **F** fp8 | parakeet | 10.7 | 13.6 | 14.6 | 17.0 | 0/100 | 0/100 | n/a |

**The length ladder**, clips concatenated, 5 repeats per rung, stopping at
production's own `MAX_BUFFER_S = 60.0`. Medians, with each arm's spread
(max − min over its 5 repeats) beside it, because threshold S1 is written
against the spread and not against the median alone:

| chars | audio s | **S median** | S spread | **F median** | F spread | S ms/tok | F ms/tok |
|---|---|---|---|---|---|---|---|
| 44 | 3.1 | 205.8 | 2.1 | **101.7** | 1.5 | 22.84 | 12.72 |
| 94 | 6.5 | 426.3 | 63.7 | **222.2** | 43.0 | 21.82 | 11.53 |
| **187** | 13.0 | **878.3** | 45.4 | **466.1** | 108.6 | 20.55 | 11.47 |
| 309 | 23.1 | 1,454.3 | 54.2 | **745.0** | 64.6 | 20.58 | 10.67 |
| 441 | 32.2 | 1,757.6 | 154.9 | **916.4** | 136.3 | 18.62 | 9.82 |
| 627 | 45.1 | 1,615.8 | 186.7 | **907.9** | 67.1 | 12.05 | 6.69 |

Parakeet's column at the same rungs, from the same interleaved runs: 10.2,
19.6, 31.4, 50.4, 72.2, 107.6 ms — which reproduces results 103's published
116 ms at 789 characters and is the cross-check that lets the Granite columns
be believed.

**S1 is met and not narrowly.** At 187 characters the difference is
878.3 − 466.1 = **412.2 ms** against a combined spread of 45.4 + 108.6 =
154.0 ms.

**S2, the bandwidth hypothesis, is CONFIRMED.** ms per output token — the
count taken from the engine's own `/tokenize`, never from this client — falls
from 23.23 to 12.63 on the clips and from 20.55 to 11.47 at the 187-character
rung: **a 45% cut, from halving the bytes each decode step must read.** 279
inferred the mechanism from a correlation (r 0.83 against output characters);
this is the same claim tested by intervening on it, and the intervention
lands where the hypothesis says it should.

Read against the deadline Ryan set: **the stock recipe is over 1,000 ms from
309 characters onward; fp8 is under it at every rung measured, including 627
characters, which is past his p99 of 575** (results 103 stage 1(a), n=3,104:
p50 32, p95 187, p99 575, max 789).

### 5.2 And it costs nothing in accuracy

Scored with results 103's own `wer()` and `toks()`, lifted by
`bench/279/gx10-2/b2_accuracy.py` — the same scorer, unmodified, run over
each arm's transcripts.

| arm | engine | overall | names (6) | homophones (2) | cut (2) |
|---|---|---|---|---|---|
| S stock | granite | **0.0250** | 0.0417 | 0.0000 | 0.0000 |
| F fp8 | granite | **0.0250** | 0.0417 | 0.0000 | 0.0000 |
| either | parakeet | 0.0679 | 0.1131 | 0.0000 | 0.0000 |
| 103 B.1 | parakeet | 0.0679 | 0.1130 | — | — |

**W1 PASS** (0.0250 ≤ 0.0679, the brief's shipping gate). **W2 PASS** — the
threshold allowed fp8 to be 0.0100 worse and it is **0.0000** worse.
Determinism (279's R1) holds in both arms: 0 of 20 (engine, clip) pairs vary
over 400 transcripts.

**And the transcripts are all but identical.** Of the ten clips, **nine are
byte-identical between the stock and fp8 arms**; the tenth, `n01`, differs by
a trailing full stop (`...in that turn.` against `...in that turn`), which
`toks` strips and which no reader of a turn would see. The four known
misrecognitions behave identically in both arms: `Sortformer` FIXED, `coxa`
FIXED, `Nemotron` and `tripod gait` still wrong — and still wrong *the same
way* as Parakeet, which is 279's finding that those two are properties of
the words rather than of the model.

### 5.3 Lever (b), a W4A16 checkpoint: NONE FOUND

Census, command first:

```
curl -s -G https://huggingface.co/api/models \
  --data-urlencode search=granite-speech \
  --data-urlencode limit=1000 --data-urlencode full=true
```

**154 models**, filtered on `w4a16|awq|gptq|compressed-tensors|int4|4-bit|
marlin` in the id or the tags: **6 hits, none of them loadable by vLLM and
none of them this checkpoint.**

| hit | format | why not |
|---|---|---|
| `divydeep/granite-speech-4.1-2b-mlx-4bit` | MLX | Apple Silicon runtime |
| `mlx-community/granite-4.0-1b-speech-4bit`, `-mxfp4` | MLX | and a different model |
| `qwertz92/ibm-granite-speech-4.1-2b-nar-q4-rtn-onnx` | ONNX | ONNX Runtime, and the `-nar` variant |
| `youknowwho123/granite-speech-4.1-2b-nar-cuda` | ONNX | as above |
| `nicknochnack/granite-speech-3.3-8b-4bit` | bitsandbytes | a different, larger model |

No AWQ, GPTQ or compressed-tensors W4A16 of `granite-speech-4.1-2b` exists on
the hub at this reading. The raw listing is kept at
`~/bench-archive/285/hub-granite-speech.json` so a later task can re-run the
filter rather than the search. **Lever (b): none found**, and with fp8
already inside the deadline at every measured length there is nothing it
would have been needed for.

### 5.4 Lever (c), CUDA graphs: ON, in both arms, quoted

Not an arm — a thing to confirm rather than change. From each engine's own
boot:

```
enforce_eager=False
'cudagraph_mode': <CUDAGraphMode.FULL_AND_PIECEWISE: (2, 1)>
Capturing CUDA graphs (PIECEWISE): 100%|...| 51/51 [00:18<00:00,  2.77it/s]
Capturing CUDA graphs (FULL):      100%|...| 35/35 [00:30<00:00,  1.14it/s]
```

51 piecewise and 35 full graphs captured in the stock unit, 51 and 35 again
in the fp8 arm. There is nothing to switch on: the recipe was never running
eager, and `--enforce-eager` appears nowhere in it. The lever is closed as
**already taken**.

---

### 5.5 Lever (e), keep-warm: REFUTED, and the threshold said so first

279 3.2 measured a 58 ms difference between leading and following a Parakeet
call and the brief asks whether that reproduces as cache cooling. Threshold
E1 required the 120 s median to sit **at least 50 ms above** the 0.15 s
median before a keep-warm request could be proposed. The ladder, one clip
(`n01`), 3 repeats per gap, the gap taken BEFORE the measured request so the
call that is timed is the one that waited:

| gap before the request | n | median | min | max |
|---|---|---|---|---|
| 0.15 s | 3 | 103.2 ms | 102.5 | 104.2 |
| 5 s | 3 | 103.2 ms | 103.0 | 106.0 |
| 30 s | 3 | **101.9 ms** | 101.8 | 102.3 |
| 120 s | 3 | 103.1 ms | 102.7 | 106.0 |

**0.1 ms between a 0.15 s pause and a two-minute one**, against a threshold
of 50 ms, and the 30 s rung is the *fastest* of the four. There is no
cooling to keep warm against: 279's 58 ms was an ordering effect inside an
interleaved pair, exactly as that section called it, and not evidence about
idleness. **No keep-warm request is proposed and none ships.** Recorded as a
negative with its power stated: n=3 per rung resolves a 50 ms effect
trivially (the within-rung spread is under 4 ms), so this is a tested
negative and not an untested one.

Not pursued, as the brief says: speculative decoding (no draft model exists
for Granite Speech; n-gram lookup has no prompt text to match against,
because `get_generation_prompt` builds the user turn from a hardcoded
literal — 279 section 0).

---

## 6. The client: the model is a knob and the row names the engine

`brain/src/brain/gateway_voice/second_pass.py`, `config.py`, `row_keys.py`,
`marks.py`, `session.py`. Cited by symbol, not by line.

- **`second_pass.MODEL`** is the new module constant and its value is
  `"parakeet-tdt"`, the literal `_post` carried before. `VoiceConfig.
  second_pass_model` defaults to it and `from_env` reads
  `BRAIN_VOICE_SECOND_PASS_MODEL`, so **a brain that sets nothing sends
  exactly the bytes it sent before this landing**. An empty or whitespace
  knob reads as the default and not as an empty form field.
- **`_post` takes `model` as a REQUIRED fifth positional parameter.** It
  could have had a default; it does not, on purpose. `transcribe` fails open
  on `TypeError` through its `except (…, ValueError, …)` chain, so a test
  double one parameter behind production would have read as "the engine
  declined" forever — which is CLAUDE.md's incident 256 (a two-positional
  store double let the `tool_call` row never be written once in production).
  `test_a_post_double_carries_production_s_signature` pins the arity with
  `inspect.signature`.
- **`SecondPassResult.model`** carries what the request named, and it is
  `None` in exactly one case: no audio, so no request. A timeout and an error
  both name the engine, because "Granite missed the deadline" and "Parakeet
  missed the deadline" are the two facts the day after the swap most needs to
  tell apart.
- **`MARKS_SECOND_PASS_MODEL` (`second_pass_model`)** joins the `turn_marks`
  block, declared in `TURN_MARKS_WRITES` and `TURN_MARKS_READS`, taken from
  the RESULT rather than from the config so the row says what the request
  carried and not what the config would have carried.
- **Fail-open is unchanged in every branch**, and the existing arms that
  prove it still pass.

### 6.1 The tests, and each was seen to fail first

Seven new tests in `tests/rules/test_second_pass.py`; every existing `post`
double was moved to production's five-parameter signature.

| test | what it pins |
|---|---|
| `test_the_model_knob_defaults_to_the_literal_the_gateway_already_sent` | the default is `MODEL` by identity, in the dataclass and in `from_env({})` |
| `test_the_model_knob_is_read_and_an_empty_one_is_not_an_empty_field` | the knob is read; whitespace reads as the default |
| `test_the_deadline_knob_is_read_and_1000_is_reachable` | the value Ryan writes reaches the config as `1000.0` |
| `test_the_model_the_caller_names_is_the_model_the_request_carries` | through `transcribe` to the double and on to the result |
| `test_the_multipart_body_carries_the_model_part` | **the WIRE**: the real `_post` builds the real body and the `model` form field holds the knob's value, with `parakeet-tdt` absent from it |
| `test_a_post_double_carries_production_s_signature` | the arity, so a stale double raises instead of reading as a decline |
| `test_a_miss_names_the_engine_it_missed_on` | a timeout still returns the streaming text AND names the engine; a 401 likewise |
| `test_no_request_means_no_engine_is_named` | `model is None` in the one case nothing was sent |
| `test_the_row_carries_the_engine_the_turn_was_sent_to` | the key reaches `build_turn_marks_row` |
| `test_the_session_sends_the_configured_model_and_records_what_it_sent` | the WIRING, driven through `VoiceSession._maybe_second_pass`, the only production caller |

**Seen to fail before they were trusted.** The pre-fix code was reproduced in
the tree — the literal put back in `_post`'s body, `model` given a default,
`model=model` dropped from the timeout branch, and the session's `model=`
argument removed — and the suite was run: **4 failed, 24 passed**, failing
exactly `test_the_multipart_body_carries_the_model_part`,
`test_a_post_double_carries_production_s_signature`,
`test_a_miss_names_the_engine_it_missed_on` and
`test_the_session_sends_the_configured_model_and_records_what_it_sent`. The
mutation was then reverted and the suite was green again (28 passed), with
`git status` showing the tree back to the intended change.

`tests/rules/test_row_keys.py`'s round trip (`set(row) == TURN_MARKS_WRITES`)
holds with the seventh key, in both directions.

---

## 7. What Ryan writes, and the way back

**gx10-1 publishes; this box does not, and did not.** The three lines go in
`~/.config/hexapod/brain.env` on gx10-1, which only Ryan can write:

```
BRAIN_VOICE_SECOND_PASS_URL=http://192.168.88.3:18806/v1/audio/transcriptions
BRAIN_VOICE_SECOND_PASS_MODEL=granite-speech-4.1-2b
BRAIN_VOICE_SECOND_PASS_DEADLINE_MS=1000
```

Then gx10-1: a name-only parse of the file, the quiet gate, a brain restart,
and a step line reading those three names from the child's environ (names
only, never the key beside them) and the first `stt_source` row.

**The way back** is the three lines reverted — `stt-second-pass.service` on
:18804 was never stopped and still answers — or `BRAIN_VOICE_SECOND_PASS=0`.
Reverting the URL alone is enough: the model knob is inert against Parakeet,
which accepts the short name either way, but a 1,000 ms deadline pointed at
Parakeet is simply a deadline nothing reaches, so all three go together.

**What the brain will send as the key is already right and was checked.** The
gateway's `second_pass_key` falls back to `BRAIN_VOICE_STT_KEY`, which on
this box equals the `api-key:` the two live STT units serve under, and the
Granite unit takes that same value. No new secret crosses any boundary and
none is in this file.

---

## 8. Faults and deviations, mine, named

1. **The unit was proved from a link into the worktree, not the live tree.**
   `~/.config/systemd/user/stt-granite.service` pointed at
   `/home/ryan/build/wt-269/deploy/gx10-2/stt-granite.service` for every
   measurement above, because the live tree cannot hold a file that is not
   yet on origin and nothing is committed in the live tree. The unit's
   `ExecStart` carries no repository path — that is why it is a self-contained
   `sh -c` rather than a wrapper script — so the bytes under test are the
   bytes that ship. Part 9 records the canonical relink.
2. **`--memory 40g` ships unexercised as a limit.** It was never approached
   (peak host cost 19.3 GiB), so it is a guard whose firing path has not been
   seen. Listed as untested rather than claimed.
3. **The brief's "MemAvailable never below 25.6 GiB" was crossed** by the
   stock arm, at 24.42 GiB. Part 3 says why that is the box's residency and
   not this engine's cost, and the watchdog's 16 GiB floor is the figure that
   protects anything.
4. **Each arm's WER is scored on ONE transcript per (engine, clip)**, the
   first, which is only sound because determinism held (0 of 20 pairs vary).
   That is 279's own convention and it is restated rather than assumed.
5. **The fp8 arm ran as a bench container, not through the unit**, because
   the box has room for one Granite at a time. The arm's argv differs from
   the unit's in the container NAME and nothing else, and the shipped unit
   was then restarted under `--quantization fp8` and re-driven (part 9), so
   no figure is published from an argv the unit does not have.
6. **279 had an arm this task did not re-run**: the keyword/house-word arm.
   Nothing here depends on it, and fp8 cannot reintroduce a field the model
   never reads.

---
## 9. Close: the shipped unit, re-driven, and the box at the end

The fp8 unit was started at **02:12:25Z** and its own lines read before it
was called started:

```
non-default args: {... 'host': '192.168.88.3', 'port': 18806,
 'max_model_len': 4096, 'quantization': 'fp8',
 'served_model_name': ['granite-speech-4.1-2b'], 'gpu_memory_utilization': 0.12}
Selected CutlassFP8ScaledMMLinearKernel for Fp8PerTensorOnlineLinearMethod
init engine (profile, create kv cache, warmup model) took 81.51 s (compilation: 0.48 s)
Application startup complete.                                   02:14:46Z
stt-granite: ready on http://192.168.88.3:18806/v1/models -- 401 unkeyed, then 200 keyed
```

142 s from start to the barrier. The RUNNING CHILD's argv was read flag for
flag out of `/proc/<MainPID>/cmdline` rather than from the unit file, and it
ends `--host 192.168.88.3 --port 18806 --gpu-memory-utilization 0.12
--max-model-len 4096 --quantization fp8`. One listening socket:
`192.168.88.3:18806`. Per-process GPU 13,435 MiB; MemAvailable 25,514,868 kB
(24.35 GiB) with all five engines resident.

**Driven once more through production's `transcribe()`**, 401 then 200 again,
`source=second_pass`, **200.1 ms** (the first request after a boot; the warm
p50 for this arm is 122.1 ms), `model_on_result=granite-speech-4.1-2b`,
transcript `'sortformer tagged two speakers in that turn'`.

**Stopped and verified gone, not assumed**, for the one container this task
created and removed: the fp8 bench arm's init PID 3601583 was recorded
first, `docker stop -t 30` was given the container's exact NAME — no pattern
match, per the rule that `pkill -f` and `pkill -x` have taken this box's
shell, brain and live STT before, and that the stand-in and the live STT
share the `nemo-speech` binary — and `/proc/3601583` was then confirmed
absent.

**The live units at the close**, read and not presumed: `stt-nemo-speech`
active, `stt-second-pass` active, `tts-qwen3-vc` active,
`tier-b-qwen36-a3b` active, both their containers still up.

**Nothing was deleted that this task did not create.** No model, cache or
image was removed; `hexapod-vllm-audio:v0.28.0` (30.9 GB) and the 4.6 GB
checkpoint are 279's and stay.

`du` at close: `bench/285/gx10-2/` 132 KB (nothing over 1 MB; the 5 MB rule
is not approached), `~/bench-archive/285/` 772 KB. The two 85 KB per-record
arm files and the 184 KB 1 Hz record stay in the archive with their sha256
in `bench/285/gx10-2/out/SHA256-archive.txt`; `out/arm-summary.json` carries
the derived figures this file quotes.

Raw, under `bench/285/gx10-2/`: `THRESHOLDS.md`, `b1_drive.py`, `b2_arms.py`,
`serve_arm.sh`, `out/`. Outputs under `~/bench-archive/285/`:
`armS-clips.json`, `armS-rungs.json`, `armS-wer.json`, `armF-clips.json`,
`armF-rungs.json`, `armF-wer.json`, `armF-idle.json`, `b1-drive.json`,
`b1-drive-fp8.json`, `mem-1hz.csv`, `watchdog.log`,
`hub-granite-speech.json`.

### 9.1 What is owed, and by whom

1. **Ryan**: the three `brain.env` lines in part 7. Nothing else in this task
   can proceed without them, and gx10-1 cannot write them.
2. **gx10-1**, after he has: the publish (quiet gate, brain restart, step
   line from the child's environ and the first `stt_source` row), then a day
   later the read — the `stt_source` split by `second_pass_model`, the
   second-pass latency p50/p95, the differ rate, the same window the day
   before as the control, over his turns only (`source IN ('voice','web')`,
   bench sessions excluded, queries attached). **His word on whether names
   come through is the measurement that matters**; he is asked for it in
   plain words, not for a scripted read.
3. **The canonical link.** This box's units are symlinks into the LIVE
   tree's `deploy/gx10-2/`, and the measurements above ran against a link
   into the worktree (part 8, deviation 1). The relink to
   `/home/ryan/repos/Hexapod/deploy/gx10-2/stt-granite.service` follows this
   push and the live tree's `git pull`, by `disable`, `link`, `enable`, with
   the unit's bytes unchanged; it is recorded in section 10 below.

---

## 10. The canonical link, after the push

Landed: `2c92edd66295f62f6dcfff5a44a951187b95b47c`, tree
`99d3384eaf9ff8d36c7b0446f54f2b133ead1bbb`, confirmed by
`git merge-base --is-ancestor <hash> origin/main` after a fetch. Receipt
`gates285a`: **LIGHT** by the classifier ("no perception path, no
replay-marked test, no shared test infrastructure, and nothing collected
only by test-overlay"), `sum-of-exits 0 over 2 gates: lint 0 test 0`,
**10,505 passed, 15 skipped, 17 deselected, 1 xfailed**, dirty-lines 0 at
both ends, the live set (17, with the replay-marked tests) out of scope by
`-m "not replay and not live"`, and `tests/rules/test_second_pass.py` re-run
alone per-file: 28 passed.

The live tree pulled that commit and the unit was relinked to it, closing
part 8's deviation 1:

```
Removed  "/home/ryan/.config/systemd/user/stt-granite.service"      (the worktree link)
Created  ~/.config/systemd/user/stt-granite.service
           -> /home/ryan/repos/Hexapod/deploy/gx10-2/stt-granite.service
Created  ~/.config/systemd/user/default.target.wants/stt-granite.service -> the same
LoadState=loaded  ActiveState=active  SubState=running  UnitFileState=enabled
MainPID=3610085   (unchanged across the relink -- the bytes are identical, so nothing restarted)
```

`diff` of the live tree's copy against the worktree's: identical. The unit
is **enabled**, so it comes back with the box; it serves nobody until the
three lines in part 7 are written.

Driven once more after the relink, through production's `transcribe()`: 401
unkeyed, 200 keyed, `source=second_pass`, **104.3 ms**,
`model_on_result=granite-speech-4.1-2b`
(`~/bench-archive/285/b1-drive-canonical.json`). The live units at this
moment: `stt-nemo-speech`, `stt-second-pass`, `tts-qwen3-vc`,
`tier-b-qwen36-a3b` and `stt-granite` all active; MemAvailable 26,421,748 kB
(25.20 GiB); disk 147 GB free of 917 G, 1 GB less than at the start and none
of it this task's (no model or image was downloaded).

The 1 Hz record was stopped at the close: **2,488 samples**,
2026-10-26T01:50:05Z to 02:32Z, spanning both loads, both stops and the
relink. The watchdog never fired at its 16 GiB floor.

**This section is the one thing in this file written after its receipt**, as
a docs-only commit, because the canonical link cannot exist until the push
it follows.
