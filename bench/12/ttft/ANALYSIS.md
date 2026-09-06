# Request 2's TTFT in `first_clause_hold`, and what a cheaper continuation costs

**What this is.** The peer's bounded item on task 12: *"explain request 2's
1.2 s TTFT with 15,680 tokens cached (about 480 uncached should cost 0.5 s)
and whether the underrun delta is that re-prefill landing mid-stream; if a
cheaper continuation exists ... measure it once."*

**Phase 1 (below) is arithmetic over recorded data only.** No turn was sent to
the brain, no unit was restarted, nothing was written to the live store, and
Tier A/B were not touched. Every number comes from files already committed
under `bench/11/addendum/`. **Phase 2** is the one option worth building,
built behind a knob that is **off**, with the measurement the next agent
should run.

Written 2026-09-06 on `gx10-1`, against
`bench/11/addendum/runs/{continuous,first_clause_hold}/` and
`bench/11/addendum/flip/`, i.e. the arms recorded in
`docs/results/11-addendum.md` **## Measurement** (14:15:43–14:20:55Z and
14:24:33–14:29:28Z).

---

## 0. The premise, corrected first

**Request 2's TTFT is not 1.2 s. It is 627–776 ms (p50 681).**

The 1.199 s is the arm table's `TTFT` column, which `bench/10/turn_chain.py`
defines as the turn's **`send -> first delta`** — the Pi's `chat send` to the
first `state=delta` — not a Tier A request's time to first token. The
per-request number is on the gateway's own `model_gateway` ledger rows, which
carry `burst=1` / `burst=2`:

```
$ grep 'tier=a ' bench/11/addendum/runs/first_clause_hold/ledger-audit.txt
```

| turn | request 1 TTFT | request 2 TTFT | request 2 `prompt` / `cached` / uncached |
|---|---|---|---|
| `r573af2d1bc62` | 332.7 ms | **766.3 ms** | 16202 / 15680 / 522 |
| `r7aae4cf1ea41` | 322.6 | **671.8** | 16132 / 15680 / 452 |
| `rb927f6ff9d28` | 315.9 | **679.9** | 16153 / 15680 / 473 |
| `rd5bb1586fdd7` | 342.3 | **684.5** | 16175 / 15680 / 495 |
| `rd0b06008083d` | 324.6 | **681.1** | 16161 / 15680 / 481 |
| `r54ab01bfd6ab` | 317.9 | **670.7** | 16127 / 15680 / 447 |
| `r632ea2206044`* | 303.3 | **437.0** | 16143 / 15680 / 463 |
| `r369830a8ac97` | 392.7 | **775.7** | 16203 / 15680 / 523 |
| `rc6aec1dbf6a9` | 340.1 | **627.1** | 16184 / 15680 / 504 |

\* the split half, not one of the arm's ten joined turns. Nine aborted
requests in total; the two turns with `abort_used: false` have no request 2.

**Where the other ~870 ms of the 1.199 s goes: the tier B floor classifier.**
Every turn whose gate reads `floor:shadow:classifier:...` makes one Tier B
call first, and it is on the critical path — it finishes 25–35 ms before the
Tier A request starts:

```
$ grep 'tier=b ' bench/11/addendum/runs/*/ledger-audit.txt
tier=b ... ttft_ms=830.192 total_ms=830.242 prompt=232 cached=0 completion=15
tier=b ... ttft_ms=822.891 ... 831.213 ... 824.206 ... 835.584 ... 837.351
```

812–840 ms, 232–298 prompt tokens, **`cached=0`** (Tier B has no warmed
prefix). The check that this is the whole difference: the four turns of the
two arms whose gate reads `floor:solo` make **no** Tier B call, and their
turn-level TTFT is **0.314, 0.321, 0.335, 0.335 s** — request 1's TTFT plus
~15 ms — against 1.053–2.588 s for every turn that classified.

| the 1.199 s, per line | ms | evidence |
|---|---|---|
| tier B floor classifier (232–298 tok, cached 0) | 812–840 | `ledger-audit.txt` `tier=b` rows; absent on the four `floor:solo` turns, whose TTFT is 0.314–0.335 s |
| brain glue: classifier return → Tier A submit | 25–35 | `tier=b` row `ts` vs the Tier A row's `ts - total_ms` |
| Tier A **request 1** TTFT | 302–393 | `tier=a burst=1` rows |
| = turn `send -> first delta` | ~1.16–1.23 | `chain.txt`, `measure.md` |

So the peer's 1.2 s is real, but it is request **1**'s turn, and most of it is
Tier B. Everything below prices request 2's own 681 ms.

---

## 1(a). The 681 ms, per line

### The prefill rate, fitted from the data rather than assumed

Twenty Tier A requests in the two arms were issued while **no TTS synthesis
was in flight** (see §1a.4 for how that was decided). Least squares over
`(uncached_tokens, ttft_ms)`:

```
TTFT_quiet(ms) = 102.0 + 0.4840 * uncached       n = 20, residual sd 13.1 ms
```

That is **0.48 ms per uncached token**, not the ~1 ms/token the peer's "480
uncached should cost 0.5 s" assumes. At 480 tokens the fit says **334 ms**,
and the measured quiet requests at 431–523 uncached are **302–393 ms**.

Three independent corroborations, all from files not in the fit:

* **`/health` prefix warm** (`bench/11/addendum/12-final-health.json`):
  `prompt 15967, cached 15680` → **287 uncached in 327 ms**. Fit predicts 241;
  a warm is a non-streaming call with its own overhead, so this is the loose
  one.
* **The flip probes** (`bench/11/addendum/flip/probe.txt`, `probe-hold.txt`),
  on an otherwise idle box: 336 uncached → 282 ms (fit 265), 343 → 282 (fit
  268), 382 → **259 ms** (fit 287). Within ±28 ms with no fitting.
* **The abort probe** (`bench/11/addendum/01-`, `02-abort-probe*.txt`),
  ~60-token prompts with **no** warmed prefix: TTFT 121–189 ms and
  continuations **122–144 ms**. Extrapolating the fit to a 60-token prompt
  gives 102 + 29 = **131 ms**. The intercept is the same with a 15,680-token
  cached prefix in front of the request and with none — which is the
  measurement of the next line.

### The budget

| line | ms | measured or inferred | evidence |
|---|---|---|---|
| fixed per-request floor: HTTP, chat-template render, tokenisation, scheduler admission, the first decode step | **102** | **measured** (the fit's intercept) | the 20-point fit above; independently, the abort probe's 122–144 ms continuations at ~60-token prompts sit on the same intercept |
| prefill of request 2's **~480 uncached** tail, at the TTS-free rate | **232** | **measured** (0.4840 ms/tok × 480) | the fit's slope; the flip probes reproduce it at 336/343/382 uncached |
| **the 15,680-token cached-prefix lookup** | **≈0**, bounded **≤30** | **measured (as a bound)** | the intercept is 102 ms both with the 15,680-token prefix (20 arm requests) and without it (abort probe, ~60-token prompt, 122 ms, fit 131). A per-request cost of the big prefix would have to show up as a difference between those two intercepts; it does not |
| **queueing behind request 1** | **0** | **measured** | `vllm-metrics.csv`, 421 samples at 1 Hz: `num_requests_running` never above 1, `num_requests_waiting` **never above 0**. Sampled inside every hold window, `running/waiting` reads **0/0 at least once between request 1's abort and request 2's submit** on 9 of 9 aborted turns. Request 1's slot was free before request 2 asked for it |
| **GPU contention: the TTS synthesising this reply's opening clause** | **+353** | **measured** (busy − quiet medians) | see §1a.4 |
| **modelled total** | **687** | | 102 + 232 + 353 |
| **measured total** | **681** (p50; range 437–776) | | `tier=a burst=2` rows |

Two lines are worth their own paragraph.

#### 1a.3 The cached prefix costs nothing per request — and the tail can never be cached

`cached_tokens` is **15,680 on every single Tier A request in both arms**,
requests 1 and 2 alike, and never one token more. That is not an accident of
the abort: **Tier A's attention block size on this box is 1,568 tokens**
(`brain/src/brain/context/align.py`, `DEFAULT_BLOCK_TOKENS`; `/health`
`prefix_block {tokens: 1568, source: metrics}` reading
`vllm:cache_config_info{block_size="1568"}`; the engine's own startup line
"Setting attention block size to 1568 tokens ... mamba page size"). The warmed
prefix is padded to exactly **10 × 1,568 = 15,680**.

The turn-variable tail — the Now block, the recall block, the recent turns,
the user message, the per-turn directive — is **447–523 tokens**, which is
**under a third of one block**. A partial block is never a cache hit. So:

> **Every Tier A request on this box re-prefills the whole variable tail, in
> every mode.** `continuous` does it once per turn; `first_clause_hold` does it
> twice. Nothing that shortens the tail by less than ~1,568 tokens can turn any
> of it into a cache hit.

This also settles what the addendum left open ("the continuation still hits
the whole cached prefix"): it does, and it cannot hit more, and request 1's own
tail blocks were never candidates.

#### 1a.4 The +348 ms is the TTS on the same GPU, and the continuous arm proves it

Classification: a Tier A request is **TTS-concurrent** if the brain was
sending PCM for some reply during `[submit, first token]`. Brain-side audio
windows come from `chain.txt` (`attach` row: `attach_ts + eos>audio`, for
`audio` seconds) plus the two split-half runs the chain does not carry
(`r73cbc5cdaaa5`, `r632ea2206044`, from `pi-journal.txt`'s `ws-speak summary`
and the ledger's `first_audio wall` lines).

| group | n | TTFT min / p50 / max | mean |
|---|---|---|---|
| **TTS-free** | 20 | 301.9 / **327.9** / 392.7 ms | 329.7 |
| **TTS-concurrent** | 11 | 437.0 / **681.1** / 800.3 ms | 686.9 |

The delta of medians is **+353.2 ms**; the delta of the two fits' predictions
at 480 uncached is **+353 ms**. Fitting the concurrent group separately:

```
TTFT_busy(ms) = 242.6 + 0.9263 * uncached        n = 11, residual sd 91.8 ms
```

The slope **doubles** (0.48 → 0.93 ms/token) and the intercept goes up 141 ms
— the prefill kernel and the request's fixed work each get about half of what
they got alone. (The concurrent group's residual is seven times the quiet
group's, which is what "sharing a GPU with a variable second workload" looks
like; the medians, not the fit, are what the budget uses.)

**How a request was put in a group.** `budget.py` uses the brain's own audio
windows from `chain.txt` (`attach + eos>audio`, for `audio` seconds) and
**not** the Pi's playback window, which runs tens of seconds past the last
frame the brain sent (`ra203b7bf050a` played for 54.23 s against 23.6 s of
frames) and would score four requests as concurrent when the TTS had
finished. Two requests sit beside a **split-half** reply that has no `attach`
row; both are named in `budget.py`'s `SPLIT_HALF_BUSY` with the line of
evidence that decides them. One request the chain scores as quiet,
`r369830a8ac97`'s request 1 at 392.7 ms, is the quiet group's **maximum** and
may well have overlapped `r632ea2206044`'s synthesis — leaving it in the quiet
group biases the fit *against* the conclusion drawn from it.

**The control that makes this causal rather than correlated is in the
`continuous` arm, which has no request 2 at all.** Two of its twelve Tier A
requests happened to be issued while the previous reply's audio was still
being synthesised:

| run | submitted | uncached | TTFT | what was on the GPU |
|---|---|---|---|---|
| `ra203b7bf050a` | 14:16:30.314 | 462 | **800.3 ms** | 27 ms after `r73cbc5cdaaa5`'s decode ended, with 26.4 s of its PCM (1,322 chunks) still to synthesise |
| `r1aa2ea8dd17b` | 14:19:56.566 | 455 | **761.8 ms** | inside `rcca5cd07f342`'s audio window (14:19:54.6–14:19:58.3) |
| the other ten | — | 431–506 | **302–349 ms** | nothing |

Same mode, same prompt shape, same 15,680 cached, same uncached count, no
abort anywhere, `num_requests_waiting` still 0 — and the same 2× on TTFT. The
penalty belongs to the TTS holding the GPU, not to the abort, not to the
continuation, and not to queueing.

`gpu.csv` agrees but cannot separate the two processes: it reads 95–96 %
utilisation and 33–42 W across both groups, because vLLM alone already
saturates the reported utilisation. It is corroboration, not the measurement.

---

## 1(b). The underruns, and whether the re-prefill is where they land

### What can be aligned exactly: the text drought

The Pi logs one `ws-speak summary` per reply with the **totals**
(`underrun_chunks`, `max_gap`, `behind`) and **no per-underrun timestamp**, so
a literal "how many underruns fall within ±N s of request-2 TTFT" is **not
answerable from the recorded data**. It is answerable for the *text*, because
the Pi logs every delta's arrival (`Proactive message received`), and that is
the thing the audio is made of.

For each hold-arm turn, taking every inter-delta gap the Pi saw and comparing
the largest one with `hold_s + request-2 TTFT`:

| run | `hold_s` | req 2 TTFT | predicted drought | **largest text gap at the Pi** | error |
|---|---|---|---|---|---|
| `r573af2d1bc62` | 0.502 | 766 ms | 1.268 s | **1.27 s** | +2 ms |
| `r7aae4cf1ea41` | 1.006 | 672 | 1.678 | **1.68** | +2 |
| `rb927f6ff9d28` | 1.006 | 680 | 1.686 | **1.68** | −6 |
| `rd5bb1586fdd7` | 1.004 | 685 | 1.689 | **1.69** | +1 |
| `rd0b06008083d` | 1.005 | 681 | 1.686 | **1.69** | +4 |
| `r54ab01bfd6ab` | 1.003 | 671 | 1.674 | **1.68** | +6 |
| `r632ea2206044` | 1.005 | 437 | 1.442 | **1.44** | −2 |
| `r369830a8ac97` | 2.763 | 776 | 3.539 | **3.54** | +1 |
| `rc6aec1dbf6a9` | 1.004 | 627 | 1.631 | **1.63** | −1 |

Nine for nine, to within 5 ms (median error +1 ms). **The hold plus the re-prefill is, on every
aborted turn, the single longest interval in which no new text reaches the Pi,
and it lands 0.05–0.25 s after the first audio frame** — the moment the Pi's
buffer holds nothing but the opening clause.

The `continuous` arm's largest text gaps, for scale: **0.11–1.40 s**, p50
0.22 s, and they are the model's own decode stalls, scattered through the
reply rather than parked at its start.

`r632ea2206044`'s `hold_s` is not in `pacing-rows.md` (that file covers the
ten joined turns only); it is `wait_s=1.005` on its own `decode_pacing` row,
which `ledger-audit.txt` prints in the per-run section. Command:

```
uv run python bench/12/ttft/gaps.py
```

### What the underruns actually track

| | `continuous` | `first_clause_hold` |
|---|---|---|
| underruns / joined turns | 11 / 10 | **18 / 10** |
| chunks | 6,354 | 6,842 |
| underruns per 100 chunks | 0.173 | **0.263** |
| **`slow` chunk arrivals** | **619 (9.74 %)** | **387 (5.66 %)** |
| turns with 0 underruns | 2 | **0** |
| turns with ≥2 underruns | 2 | **5** |
| longest text gap, p50 | 0.22 s | **1.68 s** |
| Tier A tok/s while TTS runs (arm summary) | 7.73 | 4.25 |

The discriminating row is `slow`: the hold arm's audio chunks arrive **late
less often** (5.7 % vs 9.7 %) and yet it **underruns half again as often**. Its
underruns are therefore not generally-late delivery; they are a concentrated
hole. The only concentrated hole in the data is the one above.

**The bound, stated honestly.** Both hold-arm turns with **no** request 2
(`r11167eb508ff`, `rdf5af68df2ec`; 94 and 82 chunks) still had **1 underrun
each**, as did the two shortest `continuous` turns — so there is a
~1-per-reply start-up underrun in both arms, independent of pacing. Against a
baseline of 1 per turn:

* `continuous`: 10 expected, **11 observed** → 1 excess.
* `first_clause_hold`: 10 expected, **18 observed** → **8 excess, on exactly
  the 8 aborted turns of the ten**.

So **the drought can account for the whole of the arm's underrun excess, one
per aborted turn** — but the data cannot make it *prove* it, because a drought
is neither necessary nor sufficient: `r73cbc5cdaaa5` (continuous, 1,322
chunks) took **4** underruns with a largest text gap of 0.23 s, and
`ra203b7bf050a` (continuous, 884 chunks) took **0** with a 1.07 s gap.

**Verdict.** *Inferred, strongly:* yes, the underrun delta is the re-prefill
landing mid-stream, together with the hold in front of it. *Measured:* the
drought exists, it is exactly `hold_s + TTFT₂`, it happens once per aborted
turn, it is 7.6× the continuous arm's typical gap, and it arrives 0.05–0.25 s
into playback. *Not measurable here:* the timestamp of any individual
underrun. Making it measurable needs the Pi to log a timestamp per underrun,
which is a change to `rrrobot.audio_subprocess` and out of scope.

---

## 1(c). Cheaper continuations, designed and costed

All three of the peer's directions, priced against the fits above
(0.4945 ms/token TTS-free, 0.9263 ms/token TTS-concurrent).

### (1) A shorter reply-so-far — **rejected, it is already minimal**

`continue_final_message` needs the assistant message to carry the text the
model is to continue from, and `_stream_first_clause_hold` passes exactly
`text` — what request 1 emitted before the abort, **17–88 characters, 6–30
tokens** (`pacing-rows.md`, `first_clause_chars`). It is not "the whole 480-token
tail": the tail is the *prompt*, and both requests carry the same one, because
`base = self._messages_for(run)` is computed **once** and handed to both
`_one_request` calls (`engine.py:1059`, `_burst_request` only appends the
assistant message). Removing the reply-so-far would save ≤30 tokens ≈ **≤28
ms** and would break the continuation, which is the whole mechanism.

### (1b) Dropping the Now/recall blocks from the continuation — **rejected**

The hoped-for win was "hit more cached blocks". **It cannot happen: the block
size is 1,568 tokens and the entire tail is 447–523** (§1a.3). Shortening the
tail buys prefill time and *never* a cache hit.

* Saving: the recall block is 325–546 characters ≈ 90–150 tokens
  (`ledger-audit.txt` `recall` rows, `chars`); a Now block is tens more. Call it
  200 tokens → **~185 ms** at the concurrent rate, ~27 % of the 681 ms.
* Risks: the continuation would be conditioned on a *different* context than
  the clause it is continuing, mid-sentence — a register or content break the
  cutter cannot repair. It also guarantees the two requests' prompts diverge
  before the assistant turn, which forecloses any future block-alignment work
  on the tail. And it needs a second `ContextAssembler.build` shape.
* Verdict: worse ratio and more risk than (2), for less saving.

### (2) Issue request 2 during the first clause's synthesis — **as stated, a regression; the real interval it points at is the poll**

The release signal today is **already the earliest audible moment**. The voice
session calls `note_first_audio_sent` inside `_begin_audio`
(`gateway_voice/session.py:_begin_audio`), which runs on the **first PCM chunk
the TTS yields, before `_send_frames` sends frame 1**. Releasing "after its
first eight frames" (160 ms of audio) would be **later**, not earlier, and
would not reduce contention.

But the addendum's own audit shows the hold does not act on that mark
immediately:

```
$ grep 'AFTER first_audio' bench/11/addendum/runs/first_clause_hold/ledger-audit.txt
burst 2: started 0.046 s AFTER first_audio
burst 2: started 0.213 s ... 0.212 ... 0.209 ... 0.212 ... 0.209 ... 0.213 ... 0.246 ... 0.214
```

**0.046–0.246 s, p50 0.213 s, on all nine aborted requests.** That is
`PACING_POLL_S = 0.25` (`turn/engine.py:144`): `_await_first_clause_hold`
sleeps a quarter second at a time and reads `progress.first_audio_sent` on each
pass, so the continuation is submitted up to one poll after the audio went
out. It is also visible in `hold_s` itself — 1.003, 1.004, 1.004, 1.005, 1.005,
1.006, 1.006, i.e. four polls, on seven of nine turns.

* Saving: **0.213 s p50 off the drought** (1.68 → 1.47 s, **−12.7 %**), and off
  every downstream span of the turn. Measured, not modelled.
* Risk: **none identified.** No work moves earlier into the window where the
  TTS is synthesising the opening clause, so `eos → first audio` cannot get
  worse; the cap, the `no_session` escape and the flush nudge are untouched.
* Code: one config value, one waiter list on `SpeechProgress`, one `wake=`
  argument on the engine's `_sleep`. See Phase 2.

### (3) Do not abort; cap request 1 small and merge — **rejected, already measured**

This is task 11 Part F's shape. `BRAIN_FIRST_CLAUSE_REQUEST1_TOKENS=16` with
`BRAIN_FIRST_CLAUSE_ABORT=0` is the knob that still ships it. Part F measured
it: a 40-token burst at 6–7 tok/s outlasts the TTS, the audio is out before the
hold begins, `hold_s` 0.000–0.753 s, and it was the reason the abort was
built. Sizing request 1 by tokens cannot express "the first clause".

### (4) What the data says about the option nobody proposed

The mode's remaining cost is not the 681 ms; it is that **the whole reply after
the clause decodes at 4.25 tok/s against continuous's 7.73**, because all of it
is decoded while the TTS runs, where continuous gets a TTS-free head start.
That is the same GPU contention as §1a.4 applied to decode instead of prefill,
and no pacing knob addresses it: it is an engine-placement question (Tier A and
the TTS sharing one GB10). Recorded here so the next person does not look for
it in `pacing.py`.

---

## Phase 2 — the knob, and the measurement it needs

### What was built (default OFF, nothing enabled, no restart)

`BRAIN_FIRST_CLAUSE_RELEASE`, `first_clause_hold` only:

| value | behaviour |
|---|---|
| **`poll`** (default) | today, byte-identical: the wait sleeps `PACING_POLL_S` and reads the flag on each pass. No waiter is registered with the speaker at all. |
| `event` | the same wait, additionally woken the moment `note_first_audio_sent` fires, so the continuation is submitted **on** the mark. |

Anything else reads as `poll` — the same rule `BRAIN_DECODE_PACING` follows, so
a typo cannot turn an experiment on in front of a person.

Files:

* `brain/src/brain/turn/pacing.py` — `RELEASE_POLL` / `RELEASE_EVENT` /
  `RELEASE_MODES`, `DEFAULT_HOLD_RELEASE`, `_flag_choice`,
  `PacingConfig.hold_release` + `.hold_release_event`, and
  `SpeechProgress.add_first_audio_waiter` /
  `.discard_first_audio_waiter`, fired once by `note_first_audio_sent` and
  cleared by `reset()`.
* `brain/src/brain/turn/engine.py` — `_AudioWaiter` (captures the loop, hands
  the speaker a `call_soon_threadsafe`, **latches** a mark that arrives between
  the loop's check and its next sleep), `_audio_waiter()`, `_sleep(..., wake=)`,
  and `hold_release_mode` on the `decode_pacing` ledger row.
* `brain/src/brain/app.py` — the start-up line gains `, release <mode>` and
  `/health` `decode_pacing` gains `"release"`, so a running process says which
  side it is on (the gap `bench/11/addendum/flip/probe.txt` found).
* `deploy/brain.env.example` — the key, defaulted to `poll`, with the measured
  interval and a pointer here.
* `tests/rules/test_decode_pacing.py` — new section 12 (8 tests), plus one new
  case each in the start-up-line and `/health` parametrisations.

**Not done, deliberately:** the live env file was not touched, no unit was
restarted, and nothing was committed.

### The measurement, for the next agent

**Two arms, ten turns each, `bench/10/inputs.tsv` (the same ten inputs as
task 10, Part F and the addendum).** Arm 1 is a same-session baseline, not a
re-use of the addendum's numbers: the box, the store and the model have all
moved since 14:29Z.

```
# arm A -- the baseline
BRAIN_DECODE_PACING=first_clause_hold, BRAIN_FIRST_CLAUSE_RELEASE=poll
# arm B -- the knob
BRAIN_DECODE_PACING=first_clause_hold, BRAIN_FIRST_CLAUSE_RELEASE=event
```

Procedure, unchanged from `docs/results/11-addendum.md` **### The commands** —
reuse those scripts verbatim so the arms are comparable with the addendum's:

```
bash bench/11/partF/set_knob_and_restart.sh first_clause_hold   # + the new key
bash bench/11/addendum/box_snapshot.sh "<heading>"          > <arm>/box-before.txt
bash bench/11/partF/fixture_keepalive.sh <arm>/fixture-keepalive.log 120   # by PID
bash bench/05/gpu_sample.sh 2400 <arm>/gpu.csv                             # by PID
bash bench/11/addendum/metrics_sample.sh 2400 <arm>/vllm-metrics.csv       # by PID
uv run python bench/10/mic_feed.py --drive-speak 0 --out <arm> \
    --label ttft-<arm> --turn-timeout 420 --driven-grace 240
uv run python bench/10/pi_summary.py --chain <arm>/chain.json --ssh pollen@10.0.0.43 \
    --journal-out <arm>/pi-journal.txt --out <arm>/measure.md --label ttft-<arm> \
    --until "@$(date +%s)"
python3 bench/11/addendum/pacing_rows.py <arm>
python3 bench/10/runs/addendum/ledger_audit.py <arm>/store-snapshot.sqlite \
    <arm>/run_ids.txt --ledger-baseline N --runs-baseline N --since ...
python3 bench/11/partF/arm_summary.py <arm>
```

**First, prove the knob took**, before reading anything else:

* `/health` → `decode_pacing.release` must be `"event"` on arm B, `"poll"` on A.
* the start-up line must read `... hold 4.0 s max, release event`.
* every `decode_pacing` ledger row must carry `"hold_release_mode": "event"`.

If any of those says `poll`, the arm is void. The addendum's flip found exactly
this class of failure the hard way.

**The primary number**, from `ledger_audit.py`'s per-turn burst lines:

| | arm A (`poll`) | arm B (`event`) expected |
|---|---|---|
| `burst 2 started X s AFTER first_audio` | 0.046–0.246, p50 0.213 | **< 0.02 s on every aborted turn** |
| `hold_s`, aborted turns | p50 ≈ 1.004 (four polls) | **p50 ≈ 0.79** (the same wait, minus one poll) |
| largest text gap at the Pi (`gaps.py`) | ≈ `hold_s + TTFT₂`, p50 1.68 s | **p50 ≈ 1.47 s** |

**The secondary numbers**, which say whether the drought hypothesis in §1(b)
was right:

* `underruns` and `underruns per 100 chunks` (arm A ≈ 0.263 expected). A fall
  toward `continuous`'s 0.173 supports it; **no change falsifies it**, and the
  remaining lever is then the 4.25-vs-7.73 tok/s decode contention of §1(c)(4),
  not pacing.
* `eos → first audio` **must not move**: the hold still ends after the first
  audio either way. A change here means something else moved and the arm needs
  reading again.
* request 2's own TTFT **must not move** (627–776 ms). This knob does not touch
  prefill; if it moves, the box did.
* `slow / chunks`, `behind ms`, `max_gap ms` per turn, for the §1(b) table.

**What it cannot settle.** Whether the excess underruns are the drought is
only *inferable* until the Pi timestamps individual underruns. If that is worth
doing, it is one log line in `rrrobot.audio_subprocess` beside the existing
`underrun_chunks` counter, and it turns §1(b) from an argument into a join.

---

## Commands

Everything in Phase 1 came from these. The three analysis scripts and their
shared reader live beside this file; they read the committed arm files and
nothing else, so anyone can re-run them without a box.

```
grep 'tier=a ' bench/11/addendum/runs/*/ledger-audit.txt
grep 'tier=b ' bench/11/addendum/runs/*/ledger-audit.txt
grep 'AFTER first_audio' bench/11/addendum/runs/first_clause_hold/ledger-audit.txt
uv run python bench/12/ttft/budget.py     # the fits, the quiet/busy split, the GPU means
uv run python bench/12/ttft/gaps.py       # the Pi's text droughts vs hold_s + TTFT2, and
                                          # the per-100-chunk underrun rates, joined turns only
uv run python bench/12/ttft/windows.py    # vLLM running/waiting inside every hold window
                                          # (bench/12/ttft/common.py is the shared reader)
make lint
uv run pytest tests/rules/test_decode_pacing.py -q      # 67 passed
```

Read alongside: `docs/results/11-addendum.md` **## Measurement**,
`bench/11/addendum/runs/first_clause_hold/{pacing-rows.md,measure.md,chain.txt}`,
`bench/11/addendum/flip/probe-hold.txt`.
