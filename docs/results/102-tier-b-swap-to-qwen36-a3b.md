# Results 102: the Tier B swap to Qwen3.6-35B-A3B

Box: **gx10-2**. The swap itself is recorded in `docs/results/99-tier-b-27b-bench.md`
Part L; this file carries Part C, the trial.

---

## Part C, first read from the 1 Hz record (2026-09-25 02:4xZ)

A read only. Nothing restarted, no request sent to any engine. Source is
`~/.local/state/hexapod/1hz/2026-09-25.tsv` (9,007–9,019 samples from 00:14:00Z),
the unit's own journal, and the TTS container's `tts.timing` lines.

### The two engine starts in the swap window, from the journal

Planning's note had one process; there were **two**, because the key fix needed
a restart. Times UTC, from `journalctl --user -u tier-b-qwen36-a3b.service`:

```
process 1  container 427031
  00:03:30  Starting
  00:04:06  "Starting to load model ... Qwen3.6-35B-A3B-NVFP4 ... 739af1e7"
  00:06:51  "Starting vLLM server on http://192.168.200.2:8004"
  00:06:53  ExecStartPost: "tier-b serving on 192.168.200.2:8004" -> Started
  00:08:09  Stopping   (the -e VLLM_API_KEY fix)
  00:08:11  Stopped

process 2  container 429979  (still running)
  00:08:11  Starting
  00:08:49  "Starting to load model ..."
  00:13:20  "Starting vLLM server on http://192.168.200.2:8004"
  00:13:21  ExecStartPost: "tier-b serving" -> Started
```

**Two corrections to the note.** Process 2's serving line is **00:13:20/00:13:21Z,
not 00:12:32**, and it did not stop at 00:13:32 — it is the process running now.
`docker inspect` gives its start as `2026-09-25T00:08:11.663Z`, matching the
unit.

**The 00:07:37Z gist landed on process 1** — the 76-second window between
00:06:53 and 00:08:09 when the engine was serving **without the API key
forwarded** (results 99 Part L). It succeeded, which is consistent: an engine
with no key accepts a request that carries one. So the first production call on
the new model was answered by the unauthenticated instance, and that is the
concrete cost of the defect rather than a hypothetical.

### Tier B busy share per hour, since 00:14:00Z

```
00h   33 of 2,759 samples busy   1.20%
01h   21 of 3,599 samples busy   0.58%
02h   27 of 2,649 samples busy   1.02%
```

Busy = `tierb_running > 0` or `tierb_waiting > 0`. Under 1.3% in every hour:
the faculties' resting cadence, not load.

### Memory and pressure

```
min MemAvailable  56.36 GiB  at 02:34:16Z
max pressure_some_avg10  0.00        (never left zero in 9,007 samples)
watchdog breaches  0
```

The engine holds **50,697 MiB** of GPU steadily.

### GPU utilisation during synthesis

Six syntheses in the record so far, all at 02:05:32–02:05:44Z, `since_accept_ms`
1,103 to 2,534. Against the 1 Hz record across one of them (`rid=325cd14c`,
accepted 02:05:42.2Z, finished 02:05:44.4Z):

```
02:05:40   gpu_util  95%    gpu_mem 50,697 MiB   memavail 57.23
02:05:41   gpu_util  24%
02:05:42   gpu_util  96%
02:05:43   gpu_util  96%
02:05:44   gpu_util   0%    (finished)
02:05:20   gpu_util   0%    (quiet, for contrast)
```

So **speech drives the GPU to 95–96% while it decodes** and the box is at 0%
between turns. `gpu_util` mean since the swap is **2.32%**, max 96%.
MemAvailable does not move across a synthesis (57.23 → 57.26), so TTS's cost is
GPU time rather than memory — which is what matters for a Tier B sharing the
pool with it.

### What this does not establish

The robot has spoken, and the 35B has answered, but **no turn-latency figure is
taken here**: these are the record's own samples, not an instrumented turn.
Whether Ryan hears the difference, and whether the mind faculties improve, are
Part C's remaining questions and need gx10-1's brain-side reads, not this file.

---

# Part C, first read from the BRAIN side (gx10-1, read-only)

> Merged 2026-09-25: gx10-2 wrote the 1 Hz record above; gx10-1 wrote the
> brain-side rows below. gx10-1's read stated the 1 Hz numbers were
> unreadable from that box and had to come from gx10-2 -- they are the
> section above. Both halves kept whole.


Read taken 2026-09-25T02:25Z to 02:37Z by an Opus sub-agent of the gx10-1
worker. Store opened `mode=ro` at `~/.local/share/hexapod/hexapod.db`.
Nothing restarted, no source file changed, gx10-2 touched only by two
unauthenticated HTTP GETs over the p2p link (`/v1/models`, `/metrics`).

## The swap, from this box's own rows

`perception.gist_call` is a 1/minute probe of Tier B and gives the swap a
minute-by-minute record (all stamps this box's clock, UTC):

| stamp (2026-09-25) | gist result |
|---|---|
| 00:00:32 / 00:01:32 / 00:02:33 | ok, 1119 / 1022 / 2309 ms (the 4B) |
| 00:03:31 .. 00:06:31 | 4 x `ConnectionRefusedError` |
| 00:07:37 | ok, 5796 ms -- **not the engine now running** (see below) |
| 00:08:31 .. 00:12:32 | 5 x `ConnectionRefusedError` |
| 00:13:39 | ok, 7137 ms -- first call on the 35B, cold |
| 00:14:32 onward | ok, 503 / 345 / 236 / 454 / 251 ms ... steady |

Tier B `/metrics` at 02:37:02Z: `process_start_time_seconds` =
1.79029489154e9 = **2026-09-25T00:08:11.540Z**; `model_name="tier-b"`;
`cache_config_info` carries `gpu_memory_utilization="0.35"`,
`cache_dtype="fp8"`, `mamba_ssm_cache_dtype="bfloat16"`,
`block_size="1072"`, `num_gpu_blocks="1633"`,
`kv_cache_size_tokens="1216139"`. That is the 35B-A3B recipe of results 99,
serving.

Two things follow, neither of them in the brief:

* The engine now serving started at **00:08:11.540Z** and did not accept a
  connection until between 00:12:32 and 00:13:32 -- about **5 min 20 s from
  process start to port open**, against results 99's 91 s init on an idle
  box. B.1's own estimate ("~5 min of mute") is the one that matched, not
  the bench's init figure.
* Something answered a gist call at **00:07:37 in 5796 ms**, before the
  current process existed. So there were two engine starts in the window.
  Consistent with CLAUDE.md's own entry for this task (the first successor
  unit loaded the API key for the docker client and never forwarded it, 200
  where the 4B answered 401, fixed with the bare `-e VLLM_API_KEY` form) --
  offered as consistent-with, not proven from this side.
* Cost of the swap to the brain side: **9 gist calls lost** to
  ConnectionRefused. Zero of Ryan's turns were in flight (his last before
  the swap was 2026-09-24T23:19Z, his next 2026-09-25T00:41:42Z).

Unauthenticated `/v1/models` answers **401** (0.0011 s), so the key is
enforced.

## Windows used

* **POST (35B)** = `ts >= '2026-09-25T00:14:00'` to the read. First steady
  call 00:14:32.761Z; the cold 00:13:39 call is deliberately outside.
* **PRIOR same clock (4B)** = `2026-09-24T00:14:00` <= ts <
  `2026-09-24T02:30:00` (131 gist attempts, 00:14:22.768Z .. 02:29:30.240Z).
* **4B daytime** = `2026-09-24T09:00:00` .. `16:00:00`, used where the
  same-clock window is on the wrong side of an instrument change.

Bounds written without a trailing `Z` to the column's millisecond
precision and driven against a row that must be in and one that must be
out: 00:13:39.286Z reads 0, 00:14:32.761Z reads 1. All-time gist control
14,849 rows against 141 in POST, so the bound filters.

Every `model_gateway` row in the last 48 h is `json_type(json)='text'`
(3,219 of 3,219); unwrapped with `json.loads` twice. Faculty read from
`tags.consumer`.

## 1. The floor classifier -- NOT MEASURABLE, n = 0 ON BOTH SIDES

The brief asks for live latency and the verdict distribution. There is
none to report, on either model.

`kind='gate'` ledger rows, floor element of `trace`:

| window | elements |
|---|---|
| POST | `floor:solo` 3, `floor:name` 1 (4 gate rows total) |
| the 24th | `floor:solo` 32, `floor:name` 4 (36 rows) |
| last classifier verdict of any kind | **2026-09-21T19:44:04.127Z** |

The mechanism is `gates.py:1510-1516`: `score.solo` and `score.name_hit`
both `return` before `_classify` is reached. With one person in the room
the classifier is never called. Corroborating: no `model_gateway` row in
the last 48 h carries a `tags.kind` at all (the floor classifier's calls
are tagged `kind=floor-classify`, `gates.py:1622`), and `tags` keys across
3,225 rows are consumer/session/run_id/burst/component/tool/tier/detail/
ambient_exempt only.

The knob is not the reason: the brain child (pid 2275232, the process
holding 3 fds on the store; its parent 2275227 is the `uv run` wrapper)
has `BRAIN_GATE_FLOOR`, `BRAIN_FLOOR_CLASSIFIER` and
`BRAIN_FLOOR_CLASSIFY_TIER` all **unset**, so `floor_mode=shadow` and
`floor_classifier=True` by default, and the gate rows read
`modes.floor="shadow"`. The classifier is enabled and unreached.

**This corrects C.1**: the floor classifier cannot be read on a trial day
in which Ryan is alone. To get a verdict distribution the room needs a
second person, or the solo short-circuit needs a shadow path that classifies
anyway.

## 2. The gist -- the cleanest number in this read

The perception unit has run since **2026-09-24T08:24:30Z** and has not
restarted, so the process, the prompt and the 60-token ceiling are
identical across POST and the 4B daytime window: `prompt_tokens` is exactly
340 on all 555 rows of the two windows, `finish_reason` is `stop` on all
of them.

| window | attempts | ok | call_ms p50 | p90 | max | chars p50 | ctok p50 |
|---|---|---|---|---|---|---|---|
| POST (35B) | 138 | 138 | **370.1** | 524.9 | 774.4 | 63.5 | 15.5 |
| 4B 09-24 09:00-16:00 | 417 | 417 | **848.0** | 1139.7 | 2009.7 | 68.0 | 16.0 |
| 4B 09-24 18:00-24:00 | 360 | 226 | 933.1 | 1348.4 | 5583.9 | 72.0 | 18.0 |
| 4B same clock 09-24 00:14-02:30 | 131 | 129 | 3911.7 | 4937.0 | 9180.6 | 379.0 | 78.0 |

* **Latency: p50 848 -> 370 ms, 2.29x faster; p90 1140 -> 525; max 2010 ->
  774.** n = 417 against 138. The tail improved more than the median.
* **Chars: unchanged.** 68 -> 63.5 at p50, completion tokens 16 -> 15.5,
  same prompt, same ceiling. The trade Ryan asked about is not re-opened by
  the 35B: the gist is the same length and arrives in 44 % of the time.
* **Failures: 0 of 138.**

**A confound the brief did not name, and it invalidates the same-clock
comparison for this one number.** The gist's 60-token ceiling landed at the
**perception** restart 2026-09-24T08:24:33Z, not at a brain restart. Before
it the gist ran a different prompt (306 prompt tokens), ~78 completion
tokens, ~379 chars, ~3.9 s, and recorded no `finish_reason`. So the
same-clock window 09-24 00:14-02:30 is pre-ceiling and its 379 -> 63.5
chars drop is the ceiling, not the model. The post-ceiling 4B hours are
daytime; the clock-hour mismatch is stated rather than absorbed.

**A second confound**: the 4B's last evening (09-24 16:00-24:00) lost 134
of 360 gist calls -- 52 `TimeoutError` at 16:00-17:59 then 134
`ConnectionRefusedError` at 19:00-23:59. That is gx10-2's own task-99 work,
not the 4B. The 0-of-138 post-swap failure rate must not be read as an
improvement over 226-of-360.

## 3. Tier B, the other consumers (`model_gateway`, `tags.consumer`)

`total_ms` p50, with n:

| consumer | POST (35B) | 4B same clock | 4B 09-24 09:00-16:00 |
|---|---|---|---|
| mind.predict | **1322.5** (n=21) | 4238.0 (n=5) | 4591.8 (n=5) |
| mind.preoccupation | **1642.9** (n=5) | 3981.6 (n=4) | 5265.4 (n=14) |
| mind.intent | **371.3** (n=4) | 962.8 (n=10) | 1051.7 (n=7) |
| mind.preoccupation.resolved_check | **391.6** (n=5) | -- (n=0) | -- (n=0) |
| mind.loom | -- (n=0) | 6773.4 (n=2) | 6220.3 (n=1) |
| mind.reverie | -- (n=0) | 6273.8 (n=2) | 6596.6 (n=1) |

Zero gateway errors on Tier B in POST across all 35 calls. Completion
tokens match arm for arm where both sides have rows (predict 86 vs 86,
preoccupation 106 vs 107, intent 18.5 vs 20, check 21 vs 21), and prompt
tokens likewise, so these are the same requests on a faster engine, not
shorter answers. The 2.8x to 3.5x speed-up is consistent across four
independent consumers, which is the only reason to credit it at these n.

`mind.loom` and `mind.reverie` have **no POST rows at all** -- the two
slowest Tier B consumers are unmeasured on the 35B. Their refractory is
long; a longer window is needed.

**Engine-side corroboration** (an instrument that does not share the
brain's input): at 02:37:02.822Z the engine reports
`request_success_total{finished_reason="stop"} = 177`, and `length`,
`abort`, `error`, `repetition` and `num_preemptions_total` all **0**.
Ledger rows for Tier B since 00:13:00 in the same call: 142 gist + 36
gateway = **178**, one apart (a call in flight at the boundary). Every
request the engine has served since its boot is accounted for on this side,
nothing was truncated by a `max_tokens` ceiling, and nothing was aborted.

## 4. `intent_call` rows

| window | rows | called | gated | yielded |
|---|---|---|---|---|
| POST (35B) | 4 | 4 | 0 | **0** |
| the 24th (4B), all day | 15 | 15 | 0 | 2 |

All four POST rows are inside one burst, 02:05:14.595Z to 02:05:24.779Z,
chars 49/23/14/36. `gate` is NULL on all 19 rows the table has ever held:
task 90's `states_no_intention` pre-gate has never fired.

**n = 4 does not support a yield-rate comparison** against 2 of 15. Stated
as a count, not a ratio. The instrument itself is younger than the
comparison: the first `intent_call` row ever written is
2026-09-24T07:09:59.029Z.

## 5. `reflective_pass` by outcome, and the resolution check

| window | outcome |
|---|---|
| POST (35B) | `reinforced` 4, `new` 1 (n=5) |
| the 24th (4B) | `reinforced` 38, `new` 2, blank 2 (preoccupation); loom 4, reverie 3 with no outcome |
| the 23rd (4B) | `reinforced` 33, `new` 1, blank 13 |

The blank-outcome rows carry `why = "fewer than two beats resolve"` (77
all-time, last 2026-09-24T00:35:31.312Z). Same shape either side.

### The prediction: NOT CONFIRMED. The rows cannot confirm it.

The brief predicts the 35B's two h07-shaped misses will be caught by the
resolution check. Against the rows:

* The check **ran on 5 of 5 post-swap preoccupation passes** and answered
  every time: 5 `mind.preoccupation.resolved_check` calls,
  `finish_reason=stop`, 20-21 completion tokens, no error, 374-395 ms.
  So the check is alive in production on the 35B, with a 2.7x latency
  margin against the 4B's 1061-1083 ms. That much is confirmed.
* It **refused nothing**: `resolved` came back false on all 5.
  `preoccupation.py:422-423` writes `why = "a second read finds the thread
  resolved"` on a catch and `"check failed"` on a failure. Neither string
  has ever appeared in the table; the only two `why` values all-time are
  `""` (521 rows) and `"fewer than two beats resolve"` (77).
* So the catching behaviour is **unexercised, 0 refusals in 10 firings
  across both models** -- and it is unexercised because none of the 5
  post-swap passes offered an already-resolved concern. The prediction is
  neither confirmed nor refuted; it is **untested on these rows**, and
  reporting it as confirmed because the check was up would be exactly the
  "a row that reports a mode is not evidence the mode took effect" fault.
* The baseline is thinner than the brief assumes: the resolution check's
  **first call ever** is 2026-09-24T21:20:23.891Z, at the 21:08:18Z brain
  restart. The 4B side of this comparison is 5 calls over 2.5 hours, not a
  day.

## 6. Speech -- no regression, but the instrument is younger than the baseline

`body.speaker`, `underruns_speech` per reply:

| window | replies | sum | mean | max | distribution |
|---|---|---|---|---|---|
| POST (35B) | 7 | 6 | 0.857 | **1** | {0:1, 1:6} |
| 4B, 09-24 05:57Z-24:00Z | 24 | 17 | 0.708 | **3** | {0:10, 1:12, 2:1, 3:1} |
| 4B, same clock 09-24 00:14-02:30 | 8 | -- | -- | -- | **field absent** |

`underruns_speech` / `underruns_filler` first appear at
**2026-09-24T05:57:29.387Z**, and `body.speaker` rows at all first appear
at 2026-09-24T00:59:22.439Z. There is **no `underruns_speech` in the
same-clock prior window and none anywhere on the 23rd**, so "against the
day before" is not available for this number. In the same-clock window the
undifferentiated `underruns` reads 4 over 8 replies (mean 0.5, max 1),
which is the same order.

0.857 against 0.708 at n = 7 is not a difference this read can call. What
it can say: the worst POST reply had **1** underrun, the 4B's post-counter
day had one at 2 and one at 3, and `behind_ms` p50 is 1886 ms POST against
1968 ms on the 4B day. **Nothing here is a regression Ryan would hear.**

TTS first byte (`tts_trace`, per clause, `t_engine_first_byte_ms -
t_request_ms`):

| window | clauses | min | mean | max | per-reply first byte from t0 (mean/max) |
|---|---|---|---|---|---|
| POST (35B) | 22 | 531 | 568 | **684** | 588 / 684 (7 replies) |
| 4B same clock | 73 | 557 | 583 | **688** | 582 / 600 (11 replies) |
| 4B 09-24 05:57-24:00 | 111 | 526 | 645 | **1858** | 762 / 1858 (24 replies) |

TTS is untouched: 568 vs 583 ms mean, identical maxima. The fat tail (1858
ms) belongs to the 4B's evening contention hours, not to either model.
`audio_s_per_wall_s` min is 1.075 POST against 0.53 in that same evening,
so synthesis kept ahead of playback on every post-swap reply.

Other speech rows, POST / same-clock-4B: `speech_cancelled` 3/5,
`turn_cut` 4/10, `speech_dropped` **0**/1, `run_aborted` 0/1 --
comparable, all at single digits.

## 7. TTFT on Ryan's first requests -- unchanged, as expected

`runs` FINAL rows, session `reachy` (bench sessions excluded; the only
others in the table since 09-23 are `reachy-iv` and `bench-73-d4-111722`):

| window | FINAL | ttft_ms min | mean | max |
|---|---|---|---|---|
| POST (35B) | 7 | 486 | 1212 | 1779 |
| 4B same clock | 11 | 527 | 1323 | 2578 |
| 4B rest of the 24th | 33 | 374 | 1036 | 3030 |

Per-call on Tier A (`tags.consumer='turn'`): POST 13 calls, 370/846/1641
(min/mean/max); same clock 25 calls, 441/958/2315. Tier A is untouched and
reads untouched. n = 7 turns.

## Confounds, named

1. **The brain restarted at 01:54:01Z** (unit `ActiveEnterTimestamp`;
   `brain_started` row 01:54:02.108Z) with the style block in
   `prompts/AGENTS.md`, inside the POST window. **5 of Ryan's 7 post-swap
   turns are after it**, 2 before. The TTFT comparison therefore spans a
   prefix change. I did not try to read the 13325 -> 13539 prefix from the
   `warm` rows: their `prompt_tokens` track the growing conversation
   (17,617 to 25,617 after the restart, 22,417 to 24,017 before) and cannot
   isolate the prefix.
2. **RETRY_S = 300 landed at the 21:08:17Z restart** (task 100 E.3),
   pre-swap. It also appears to be the restart that first wrote a
   `resolved_check` row, so that instrument's entire 4B baseline sits
   between it and the swap.
3. **The gist's 60-token ceiling landed at the perception restart
   2026-09-24T08:24:33Z** -- not named in the brief, and it rules out the
   same-clock gist comparison entirely (see 2).
4. **gx10-2's own 09-24 evening** (task 99's 27B stand-in and Tier B
   restarts) cost 134 of 360 gist calls and put an 1858 ms tail on TTS.
   The 4B's "last day" is not a clean 4B day.
5. **Three of the six requested instruments are younger than the 4B's last
   day**: `underruns_speech` (first row 09-24T05:57:29Z), `intent_call`
   (09-24T07:09:59Z), `resolved_check` (09-24T21:20:23Z).
6. **Eight brain restarts** on 09-24/25 (00:41:51, 02:42:28, 04:35:23,
   06:18:36, 08:12:31, 19:42:47, 21:08:18, 01:54:02Z).

## What this first read cannot support

* **Any floor-classifier statement.** n = 0 verdicts on both sides; the
  last verdict of any kind was 2026-09-21T19:44:04Z. Not slower, not
  different -- absent.
* **The resolution-check prediction.** The check ran 5 of 5 and refused 0
  of 5; no post-swap pass presented an already-resolved concern, so the
  h07 shape was never offered to it. 0 refusals in 10 firings across both
  models.
* **Any intent yield-rate comparison.** 4 rows, all in one 10-second
  burst.
* **Any `mind.loom` or `mind.reverie` statement.** 0 post-swap rows.
* **A speech-underrun ratio.** 7 replies, and no same-clock baseline for
  the field at all.
* **The 1 Hz record.** It is written by `hexapod-1hz.service` to
  `~/.local/state/hexapod/1hz` **on gx10-2**; that path does not exist on
  gx10-1 and there is no sampler unit here. Tier B busy share and GPU
  utilisation during syntheses are therefore unread, and per the
  snapshot rule they cannot be reconstructed from a single later scrape of
  cumulative counters -- no boundary snapshot was taken at the swap.
  gx10-2's own read has to supply them.
* **Ryan's ear (C.2).** Not this agent's to report.

## What it does support

The 35B-A3B is between **2.3x and 3.5x faster than the 4B on every Tier B
consumer that has rows on both sides** -- gist 848 -> 370 ms at n =
417/138 with an identical prompt and an identical output length, predict
4592 -> 1323, preoccupation 5265 -> 1643, intent 1052 -> 371, resolution
check 1074 -> 392 -- with zero errors, zero aborts, zero preemptions and
zero `max_tokens` truncations on 177 requests, and with speech and Tier A
TTFT indistinguishable from the 4B's. Nothing in these rows argues for the
way back.

## C.1 answered: what `score.solo` actually reads (gx10-1, 2026-09-25 ~08:47Z)

C.1 was recorded as unmeasurable because "with one person in the room the
classifier is never called". **That is true but not the reason, and the
difference decides what the day-two read has to arrange.**

**`solo = n_present <= 1`** -- `gates.py:900`, one line, and `n_present`
is its only input. **`n_speakers` is computed (`gates.py:1490`) and passed
to `_classify`, but it reaches only `theta`** (`gates.py:902`, the
threshold), **never the bypass.** The order at `gates.py:1511-1513` is
`name_hit`, then `solo`, then `_classify` -- so a `solo` verdict returns
before the classifier is reachable.

**`n_present` comes from the CAMERA, not from voice.** `n_present_from`
(`gates.py:512-524`) reads `state.room_now`: `_count(room["people"]) +
_unknowns(room)`. Live now: `people = 0, unknowns = 0`.

**AND IT FAILS OPEN TO SOLO.** If the room mapping is absent, or its `ts`
is older than `floor_n_present_fresh_s`, `n_present_from` **returns 1**
(`gates.py:519-523`) -- the deliberate "solo bypass", whose reason is
quoted in its own docstring: *"fail-open means SOLO means respond -- the
floor gate must never mute a one-on-one chat over a dead perception
file"*. **So the classifier is equally unreachable whenever perception is
blind or the room row is stale**, which is correct for the robot and fatal
for the measurement.

**This is why the 05:46:12Z two-speaker turn still read `floor:solo`.**
`speaker_2` was attributed on turn 7573, and the gate on that very turn
read `presence:present rest:awake floor:solo` with **0 `model_gateway`
rows carrying `tags.kind`**. The second voice never entered the
calculation, by construction.

**What the day-two read must arrange, therefore:** **a second PERSON IN
VIEW of the camera**, with `state.room_now` **fresh** -- `people +
unknowns >= 2` -- and no name in the utterance (a `name_hit` returns
before `solo` too). **A second voice is not sufficient and never was.**
Recorded so nobody spends a day waiting on the wrong condition.
