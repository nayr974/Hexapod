# Results 71: one clause of TTS lookahead — built, refuted as a cause, exonerated, parked

Brief: `docs/tasks/71-clause-lookahead.md`, with its Part C (2026-09-23 06:37Z)
and the Part C amendment (06:59Z). Box: gx10-1. Raw under `bench/71/gx10-1/`.
The service-side half is gx10-2's, `docs/results/72-tts-service-gap.md` and
`bench/72/gx10-2/`. Written 2026-09-23.

Invariant 8b in `docs/rules/turn-latency-invariants.md` is updated in the same
push: this file is the record and that file quotes it.

---

**What this file establishes.** Task 71 built one clause of TTS lookahead on
Ryan's words — *"yes we should build a clause of lookahead"*, and *"a 200ms
punctuation pause is fine"*. It was built, published, suspected of having broken
the robot's tool calls, rolled back, and then **refuted as the cause of the lost
tool calls** on four independent lines. It is **exonerated and parked** at
`BRAIN_CLAUSE_LOOKAHEAD=0`.

It is parked and not deleted because the gain it was built for is **not on this
box**. gx10-2's own clock splits the ~560 ms per-clause lead-in as 78 % codec
decode inside the TTS service, which synthesises one request at a time behind a
global lock. The lock is **not** the cause of the 560 ms — but the lookahead is
exactly what would put two syntheses in flight, so the lock is precisely what
blocks the lookahead's **gain**. The feature returns when gx10-2's `chunk_size`
or lock arm gives it something to win.

And the fault it was built to fix has **moved**. Read against live stamps over
491 boundary pairs, the TTS service's first-byte cost has **never once** run the
Pi's buffer dry — tightest margin +0.08 s. Every audible gap in that population
is a **text stall**: the brain had no next clause to send. Two faults, one
symptom, no shared mechanism, and they must not be pooled.

**Five things in here are corrections of claims this project published**, and
they carry the same weight as the findings: a miss-run series that pooled five
sessions (§11); a B.3 premise that could not guard what it was asked to guard
(§12.1); a prefix eviction that did not happen (§12.3); two live reads of two
different commits reported as one (§4); and an exposure figure that is not stable
to its own inputs (§9). Two further faults are in instruments rather than
figures: a gap demo whose decisive setting was never written down (§3) and a
harness precondition that held only by implication (§2).

---

## 1. The timeline, from the box's own boot rows

RECORDED. Every `brain_started` row of the day:

    select ts, json_extract(json,'$.commit') from ledger
    where json_extract(json,'$.event')='brain_started' and ts >= '2026-09-23T00:00:00Z'

| boot (UTC) | commit | lookahead |
| --- | --- | --- |
| 04:15:59.742Z | `e0be9bbd` | absent (pre-task-71) |
| 06:16:07.005Z | `5ee00de0` | on, Part A code |
| 08:05:13.858Z | `2f6e0f73` | on, the Part C fix |
| 08:18:56.056Z | `2f6e0f73` | **off** |

`stat` puts `~/.config/hexapod/brain.env` at 08:18:39Z, seventeen seconds before
the last boot, so the two `2f6e0f73` boots differ by that one switch and nothing
else this box can see. The env was read by exact-anchor grep only
(`grep -c '^BRAIN_CLAUSE_LOOKAHEAD=0$'` → 1), never printed.

**The park is in the env, not in the code.** `VoiceConfig.clause_lookahead`
defaults to **1** (`gateway_voice/config.py:165`, read from the environment at
`:223`); the serial path is what `BRAIN_CLAUSE_LOOKAHEAD=0` selects. A reader
who checks the default and concludes the feature is off will be wrong.

## 2. Part A: the build, and the checks seen to fail first

RECORDED. `_run_queue` was split into a producer and a sender, and the serial
loop was left **unedited** beside them — `_start_worker` (`session.py:2353`)
branches on `_lookahead` and spawns one or the other. That is deliberate:
invariant 8b's 574.5 ms was measured against `_run_queue`, so a rollback that
ran a reimplementation of it would be a third behaviour, not a way back.

The sequence tests were run against a `git archive HEAD` copy of the tree on
tmpfs — the serial pipeline — before they were trusted:

    D=/dev/shm/task71-serial
    git archive HEAD | tar -x -C "$D"
    cp tests/rules/test_clause_lookahead.py "$D/tests/rules/"
    cd "$D" && PYTHONPATH="$D/brain/src:$D/body/src:$D/mind/src:$D/perception/src" \
      .venv-of-the-real-tree/bin/python -m pytest tests/rules/test_clause_lookahead.py \
      -p no:randomly --tb=short -q

**Six of six sequence tests fail on the serial code; the switch-back control
passes** (`sequence-tests-against-serial-HEAD.txt`). `PYTHONPATH` is what makes
that arm honest — the venv's editable installs are plain `.pth` files appended
during site processing, so a `PYTHONPATH` entry shadows them, and that was
verified by importing and printing `__file__` before any test ran rather than
assumed.

Task 67's harness gained its fourth phase (`cancel_held`) and passed it offline
with all twelve arms and four cancel controls
(`task67-offline-report-after-fix.json`): `OFFLINE_QUALIFIED`, every control
`pass`, `post_cancel_input_bytes` **0** on each, `orphan_tasks.alive_unawaited`
empty. Three negative controls — the drain dropped, the per-record/per-frame
epoch, every epoch check at once — were run as mutated tmpfs trees against the
same phase (`mutant_a.py`, `mutant_b.py`, `mutant_c.py`).

### The harness's own precondition had to be repaired, and this is the finding

The `held` phase of `bench/67/gx10-2/package.py` asks for "clause N+1 waiting
behind clause N's **frames**" and then requires the `audio.cancelled` frame,
which contract 4.3 sends only if the clause had already sent `audio.start`.
"Frames are going out" was never in the wait, because on the pre-fix code the
other three conditions implied it: the hold could only fill with a producer
blocked inside the stream, which took long enough that the sender had certainly
started.

With the fix the `start` record is queued at the **take**, so the sender is
inside clause 0 before clause 0 has a chunk while clause 1's lane fills.
Measured at the break on the fixed tree: `sending True, clause_index 0, held
4800, speaking False, raw_bytes 0` — and the cancel was then correctly silent
against a phase that expects the frame. The phase failed `cancelled_frame_seen
False, expected True` until `sink.raw_bytes > 0` was added to its wait.

**A precondition that holds by implication is not a precondition.** It held for
one implementation and the next one broke it, silently, in the direction of a
false failure.

## 3. Part C: the fix, and the instrument that was hiding the variable

RECONSTRUCTED (a model of the pipeline, not the live path). `gap_demo.py`
measures invariant 8b's own quantity — clause N's last byte handed to the socket
to clause N+1's first — against a modelled engine and a modelled socket.

The first version of that demo **modelled the engine's time to first byte and
nothing else**, so its engine produced a whole clause the instant it was asked:
an engine of infinite speed, against which the hold saturates at any finite sink
and the producer is always blocked inside the stream. That is why it reported a
20.4 ms gap for a feature that, live, changed nothing.

The setting that was doing all the work and was never written down is the pair of
**rates**. The robot's TTS engine makes audio at 1/0.67 = **1.4925×** real time
and the live Pi socket accepts it at about **1.49×** (4.56 s handed over in
3.06 s, nine clauses) — **the same rate** — so live the hold never filled at all.
The offline harness's sink took 20 ms per 20 ms (**1.0×**, slower than the
engine), so its hold saturated at the budget, `_produce` blocked inside the
stream, and clause N+1's request left two seconds early. **The harness's sink
rate was the variable.** Both are `--engine-rate` and `--sink-rate` now, the
default arm is the live pair, and the 1.0× sink is kept as a second arm.

### The cause, found in data already on disk

`_produce_queue` awaited the whole of clause N's `_produce` before it took clause
N+1 (`session.py:2376` at `cb8d436b`, `await self._current`), so two engine calls
never overlapped. The fix is that the producer spawns N+1's synthesis while N is
still streaming; the existing `_ahead` / `_ahead_room` bound
(`_await_lookahead_room`, `session.py:2485`, called at `:2419`) limits it to one.

The four-arm demo, before and after, against a `git archive HEAD` copy on tmpfs
(`gap-demo-before-fix.txt`, `gap-demo-after-fix.txt`):

| arm | before the fix | after the fix |
| --- | --- | --- |
| live sink 1.49×, lookahead 0 | 588.8 ms | 589.7 ms |
| **live sink 1.49×, lookahead 1** | **589.5 ms**, `held_bytes_max` **0** | **13.1 ms**, `held_bytes_max` **95040** |
| slow sink 1.0×, lookahead 0 | 589.8 ms | 589.5 ms |
| slow sink 1.0×, lookahead 1 | 19.5 ms, held 94080 | 19.9 ms, held 95040 |

The serial arms are the instrument's control and come back at 588.8–589.8 ms
against the five nights' measured 574.5 ms median (558.6–575.4 by night), so the
file is measuring the quantity invariant 8b names. Before the fix the live-rate
lookahead arm read `waited_on neither` on every clause with `held_b 0` — the
producer never ran ahead. After it, the takes finally read `room` and the hold
sits at 73,920–95,040 bytes against a 96,000-byte budget.

Two tests the fix adds were run against the same HEAD copy and **failed on
behaviour, not on a missing attribute** (`fix-tests-seen-to-fail-at-HEAD.txt`).

**This is a model, and it is not the wire.** `t_end_ms` is "handed to the
socket", not "played". What the demo establishes is that the code can run ahead;
what it cannot establish is what the TTS service does when it does.

## 4. The two live reads, on two code states — and the gap did not close on either

RECORDED, from `tts_trace`'s sender-set stamps, on Ryan's own turns. **These are
two reads of two different commits and they are kept apart**, because the first
found our own bug and the second is the one that exonerated our code. Pooling
them would report a fix that worked and a fix that did not as one number.

### 4.1 Pre-fix — 06:19–06:20Z, commit `5ee00de0` (Part A code)

- The lookahead path **ran**: the sent pair (`t_first_sent_ms`,
  `t_last_sent_ms`) was non-None on every clause.
- The gap **did not close**: **566.4 ms p50, n = 8**, against the five-night
  serial band **558–576 ms**.
- **And the producer never ran ahead.** Clause N+1's TTS request left
  **0.4–1.9 ms** after clause N's last sent frame on **eight of eight**
  boundaries, and **nothing was ever held**.

That last line is the finding of this read: the feature was live, correct by
every test, and inert. It is what sent the task to §3's amendment, where
`_produce_queue`'s `await self._current` was found and the sink rate turned out
to be the variable the gap demo had never written down.

### 4.2 Post-fix — after 08:05:13.858Z, commit `2f6e0f73` (the Part C fix)

- **559.4 ms p50, n = 4** sent pairs, against the same **558–576 ms** band.

The fix worked: `gap_demo.py`'s live-rate arm went from 589.5 ms with
`held_bytes_max` 0 to 13.1 ms with the hold at 95,040 bytes, so the producer now
genuinely runs ahead. **And the boundary still did not move.**

**That is the result that relocated the whole investigation.** With the brain-side
cause removed and the gap unchanged, the remaining cost had to be on the other
side of the wire — which is what sent the question to gx10-2, and §5 is the
answer that came back.

## 5. The two-layer mechanism: where the ~560 ms is, and what the lock does

RECORDED, on gx10-2's own clock (`bench/72/gx10-2`, commit `c07bbb19`;
`docs/results/72-tts-service-gap.md` A.3). Warm, one request in flight,
`chunk_size` **8**:

| component | ms | share |
| --- | --- | --- |
| lock wait | **0.05** | — |
| setup before generation (seed, text split, voice-clone prompt) | ~110 | 16 % |
| prefill | ~29 | 5 % |
| chunk-0 decode | **434.4** | **78 %** |

**Two statements, both true, and they must not be collapsed into one:**

1. **The global lock is NOT the cause of the 560 ms.** It costs 0.05 ms with one
   request in flight. The 560 ms is codec decode of the first chunk, and
   `chunk_size` is the lever on it.
2. **The lock is precisely what blocks the lookahead's GAIN.** The service
   synthesises one request at a time — `openai_server.py:76` defines
   `_model_lock = threading.Lock()  # prevent concurrent GPU inference` and the
   PCM path holds it across the entire generation loop (`:373`, inside the
   producer thread started at `:407`). A clause sent early gets its headers at
   once and its audio one first-chunk latency after the previous clause's
   producer **releases** the lock. The lookahead is exactly the thing that puts
   two syntheses in flight, and two syntheses in flight is exactly what the lock
   forbids.

So the brain-side feature is correct and does nothing, and it will keep doing
nothing until the service can hold two. That is the whole reason it is parked
rather than reverted.

## 6. The margin, from live stamps — the fault is relocated

RECORDED, and re-runnable:

    uv run python bench/71/gx10-1/margin_by_cause.py

**Provenance, stated because it matters.** This read was first taken inline by
the planning session and published with no script, which CLAUDE.md forbids — *a
count is reported with the query that produced it*. The script was written
afterwards and every figure in §§6–9 reproduces from it exactly. It sends
nothing and opens the store read-only.

It prints **its cause rule and its own control before any number**: the control
is `tts_trace` rows all-time = **1,900**, so a zero in the columns below would be
a real zero and not a reader returning nothing. That is this project's standing
requirement that a reader be shown a window it must find rows in before its zero
is believed.

**Population:** `tts_trace` rows, `reason='audio_end'`, `session_id='reachy'`,
the **200 newest** traces, giving **533 consecutive in-reply clause pairs**.
(`tts_trace` rows are NOT double-encoded and `ts` is the column, not a key —
`json_extract(json,'$.ts')` is NULL on every one of them.)

**Split by cause, and the rule is stated before the numbers.** A pair is a
**TEXT STALL** when the next clause's `t_request` delta exceeds the previous
clause's `audio_seconds` — the brain had nothing to hand over. Everything else is
a **BOUNDARY** pair, where the text was there and the service's first byte is the
only thing between the two clauses. Margin is positive when the buffer still held
audio at the moment the next clause's first byte arrived.

| population | n | min | p10 | p50 | max | at-or-below-zero |
| --- | --- | --- | --- | --- | --- | --- |
| **BOUNDARY** | **491** | +0.08 | +0.37 | **+0.93** | +3.85 | **0/491 = 0.0 %** |
| **TEXT STALL** | **42** | −8.06 | −4.49 | **−0.78** | +1.05 | **32/42 = 76.2 %** |
| boundary, lookahead ON | 33 | | | +0.91 | | 0/33 |
| boundary, lookahead OFF | 458 | | | +0.93 | | 0/458 |

**The service's first-byte cost has never run the buffer dry** — not once in 491
pairs, and the tightest margin in the whole population is **+0.08 s**. Every
audible gap in this population is a **text stall**.

Three consequences, each worth stating on its own:

- **Two faults, same symptom, no shared mechanism.** A boundary underrun is a
  TTS-service question (`chunk_size`, the lock, the codec's phase-1 re-decode).
  A text stall is a brain question (the cutter, the model's decode rate, the
  continuation request). Pooling them produces a population whose median means
  nothing, and any fix aimed at the pooled number will be aimed at the wrong
  layer.
- **The lookahead changes nothing measurable here.** +0.91 s p50 on 33 boundary
  pairs with it on, +0.93 s on 458 with it off, 0 underruns in either. That is a
  fourth, independent reason the feature is harmless — and a fourth reason it is
  not yet worth anything.
- **The 42 text stalls are the real work**, and they are task 74's, not this
  file's.

## 7. The accrual is a per-box FITTED term, not an imported constant

RECONSTRUCTED (a fit over our own recorded stamps). The margin model needs a rate
at which the Pi's buffer accrues audio while a clause plays. Fitted from this
box's own stamps:

    gap = 0.249 + 0.738 × audio_seconds        implied accrual = 1 − 0.738 = 0.262

**gx10-2's 0.173 does not compose with our stamps.** Carried over from their
chunk lines at `chunk_size` 8 it **over-predicts our measured boundary gap by
+0.67 s at the median**. The older 0.31 over-predicts by only **+0.12 s**.

**Recorded as an OPEN ITEM, not resolved.** An accrual measured on the service's
chunk cadence and an accrual fitted on the brain's boundary stamps are not the
same quantity, and nothing here establishes which of the two the Pi's buffer
follows. What is established is the rule: **the accrual is fitted per box, with
the fit shown, and a number imported from the other box is a hypothesis until it
is refitted here.**

### An honest loose end, stated and not explained

Our fit's intercept is **0.249 s**. Our measured first byte is **0.573 s**. If
the gap were simply *production + first byte*, those two would agree. They do
not.

That implies the next clause's request goes out **before** the previous one
finishes producing — overlap on the path we call serial. **This is stated as an
item. No mechanism is offered for it, and none should be inferred from the fact
that task 71 built an overlap: the OFF-arm rows are 458 of the 491 and the fit is
dominated by them.** It is the first thing to look at if anyone re-derives this
model.

## 8. Two first-byte instruments, 13 ms apart

RECORDED, both ends of the same wire.

| instrument | p10 | p50 | p90 | n |
| --- | --- | --- | --- | --- |
| ours, per-clause `t_first_chunk_ms − t_request_ms` | 0.535 | **0.573** | 0.607 | 733 |
| gx10-2's own service clock | | **0.586** | | — |

Thirteen milliseconds apart, with ours the **lower** of the two. That is the
right sign for two clocks that differ by the fabric link only if the link is
free, and it is not; the honest reading is that the two instruments agree to
within 2 % and neither is a correction to the other. Anyone quoting a first-byte
figure says which clock it came from.

## 9. The margin model, with the 200 ms pause

`PAUSE_SENTENCE_MS = 200` (`gateway_voice/tts.py:111`, with
`PAUSE_CLAUSE_MS = 0`) is Ryan's prosody rule and it is **real zero PCM generated
locally** — it costs the TTS service nothing, so against a boundary it is **pure
cover**. It is on the row: **591 of 733 clauses (80.6 %) carry `pause_ms: 200`**
over the full population (**198 of 241, 82 %**, over the subset the figure was
first taken on — the same share on both).

The margin, with all three terms on the row and the `chunk_size` beside it:

    cover = accrual × audio_seconds + pause_s        against the service's first-byte cost

Break-even is the clause length below which the cover does not reach the first
byte. **It has two free inputs — which accrual, and which population — and the
answer is not stable to either.** Computed both ways over the full 733-clause
population by `margin_by_cause.py`:

| accrual | `chunk_size` | break-even, no pause | **with the pause** | **modelled exposure** |
| --- | --- | --- | --- | --- |
| 0.310 *(imported; the table as first published)* | 8 | 1.89 s | **1.24 s** | 91/733 → **33/733 = 4.5 %** |
| 0.310 *(imported)* | 4 | 1.16 s | **0.52 s** | 16/733 → **5/733 = 0.7 %** |
| **0.262** *(fitted, this box)* | 8 | 2.23 s | **1.47 s** | 126/733 → **68/733 = 9.3 %** |
| **0.262** *(fitted, this box)* | 4 | 1.38 s | **0.61 s** | 46/733 → **7/733 = 1.0 %** |

The first-byte cost on the row is gx10-2's own median — **0.5856 s** at
`chunk_size` 8 and **0.3609 s** at 4 — and it moves the whole table with it.

**THE MODELLED EXPOSURE RANGES 0.7 % TO 9.3 % ON THE SAME DATA**, turning only on
which constant and which population a reader picks. The 2.9 % published earlier
is the same model on the 241-clause subset at accrual 0.31; it is a fifth point
inside that range, not a separate finding.

**So the model does not get to lead, and the number it produces is not a rate.**
An estimate that swings by a factor of thirteen across its own defensible inputs
cannot be quoted as a measurement of anything. **The measured rate is 0 of 491
boundary pairs, tightest margin +0.08 s** (§6) — that is the finding, and the
margin model is written here as an *explanation* of why it comes out at zero,
never as evidence for it. Anyone quoting a percentage from this section quotes
its accrual, its `chunk_size` and its population in the same breath, or quotes
0/491 instead.

Planning asked one sentence be carried verbatim, and it is the judgement this
section supports — with the range attached, so the "3 percent" in it is read as
the modelled tail it is and not as something measured:

> **At chunk_size 8 the lookahead's problem is a 3 percent tail, a different
> feature from the one rolled back.**

(Modelled exposure at `chunk_size` 8 is **4.5 % at accrual 0.31 and 9.3 % at the
fitted 0.262**; the "3 percent" is the 241-clause reading. The sentence's force
is in *"a different feature from the one rolled back"* — a small tail on long
clauses is not the thing that was suspected of eating tool calls — and that half
does not depend on the constant at all.)

## 10. The tool-call suspicion, and its refutation

RECORDED. The claim under test: with `BRAIN_CLAUSE_LOOKAHEAD=1` the robot
promised to look something up and did not — `tool_loop` reading `iterations 0,
calls 0, ms 0, cap_hit false, truncated 0` beside `tools_offered: 9`. Full
working in `bench/71/gx10-1/item3-tool-turn-refutation.md`.

**Finding: the lookahead is not the cause.** Four independent lines.

### 10.1 There is no mechanism — the request path is byte-identical

    git diff --stat 4bf8e184 2f6e0f73 -- brain/src/brain/turn/     # EMPTY

The three task-71 commits touch `gateway_voice/session.py`,
`gateway_voice/tts.py`, `tests/`, `bench/` and docs. **Nothing under
`brain/src/brain/turn/`.** `_stream_first_clause_hold`, `_one_request`,
`_request1_tokens`, `_await_first_clause_hold` and `_tool_loop` are the same
bytes in both arms.

The voice session reaches the turn engine through exactly one object,
`SpeechProgress`, and through three of its members on this path:
`first_audio_sent`, `unspoken_chars` / `request_flush`, and `note_head_end`.
None is an input to the request. The continuation's prompt is `text_so_far`,
which is `"".join(parts)` of the engine's own emitted deltas
(`turn/engine.py:2999`, passed at `:2836`) — the session's cutter cannot reach
it. So the lookahead can change **when** the continuation is issued and nothing
about **what** it asks.

### 10.2 The prime suspect has no call site at a tool boundary

`_cancel_tts` has **five** await sites, and none of them is at a tool boundary:

| site | `session.py` |
| --- | --- |
| `aclose` | `:969` |
| `tts_cancel` | `:1742` |
| drop-speech | `:2225` |
| barge-in | `:3400` |
| aborted / error terminal | `:3732` |

A tool turn that ends `final` meets none of them.
`test_the_tool_boundary_cancels_no_synthesis` asserts the consequence on the
wire: no `audio.cancelled`, one `audio.start` for the whole reply.

### 10.3 One row settles it on its own

    rcd616dccf825   08:08:55.809Z   requests 1   abort_used false
                    first_clause_tokens 15   completion_tokens 15   calls 0

**The model emitted EOS fifteen tokens in, right after its promise.** There was
no continuation to lose, no hold to release and no clause boundary. **No
lookahead code sits between a model token and the next one.**

On the other five failures the continuation *was* issued and *did* answer: the
hold released on real audio in 0.45–0.54 s against a 4.0 s cap — the same
0.405 s as the run that worked. `request1_max_tokens` is 512 and
`first_clause_tokens` is 15–29, so the continuation carried ~483–497 tokens of
budget and its 1-to-15-token replies are not a truncation. All `runs` rows
`FINAL`, `error` empty, no `echo_suppressed` row anywhere in the window. Nothing
was dropped; the model did not emit a `tool_call` delta.

### 10.4 A sequence test drives a real tool turn and will not reproduce it

`tests/rules/test_tool_turn_lookahead.py`. A real `RunEngine` in
`first_clause_hold` with a real `ToolRegistry` and the real `pacing.PROGRESS`
registry; a real `Hub` and `RunObserver`; a real driven `VoiceSession` with its
producer, sender, hold and byte budget. Both rates are absolute clocks from
`gap_demo.py`'s live-rate arm. A fifth arm takes a **second** tool turn on the
same session, engine and registry, because the live failures were consecutive
turns in one process.

    uv run pytest tests/rules/test_tool_turn_lookahead.py -p no:randomly
    5 passed in 24.30s

**It passes at `clause_lookahead=1` and at `=0`, and it does not reproduce the
live failure.** It was seen to fail: the only way to produce the live row was to
change the **model's** script — request 2 returning prose instead of a
`ToolCallDelta` — whereupon the first assertion prints the live shape verbatim,
`iterations 0, calls 0, ms 0, cap_hit False, truncated 0`.

### 10.5 Task 73's Part C later confirmed the cause is elsewhere

RECONSTRUCTED, and labelled so by its own author. Task 73 Part C rebuilt
`rcd616dccf825`'s request from the store and sent it engine-direct — **no
session, no voice gateway, nothing synthesised, no lookahead code anywhere in the
path**. The control arm reproduced the failure at **9 of 64, 14.1 %**, in the
live row's exact shape: no tool call, `finish_reason: stop`, 5–17 completion
tokens, a sentence announcing a lookup and then EOS.

Cutting bare-promise turns out of the folded history took it to **3 of 80,
3.8 %**, Fisher p = 0.034 — which licenses task 73's D.1 and does not license
calling it a measured fix of the live fault: the reconstruction under-produces
the failure by a factor of three (the live population misses 46.3 %), and
*[CORRECTED 2026-09-23 16:4xZ: 46.3 % is 62 of 134, derived from the brief's
predicate, which results 73 Part B established cannot be rebuilt. On the
REPRODUCIBLE predicate the live miss rate is 68 of 164 = 41.5 %, cross-checked
against `bench/73/gx10-1/partB/promise-turns.csv`. The factor-of-three bound
holds on either (41.5/14.1 = 2.9; 46.3/14.1 = 3.3); the figure carried here was
the one Part B had already shown to be unrebuildable, and I quoted it all day.]*
`system_sha` `a3f96e609ca06c1e` against the recorded `d4f11f8207918327` is the
instrument that proves it is a reconstruction. **Arms 2, 3 and 4 remain at
n = 16 and are untested at that power, not refuted.**

### 10.6 What is NOT established

- **Why the model stopped asking.** No request could leave this box under task
  71's brief, so the positive account was untested here; task 73 tested it and
  named `system_context` — the per-turn directive, model-visible, never
  persisted — as a live candidate alongside ordinary variance.
- **Whether a lookahead-induced effect exists only with the real TTS engine and
  the real Pi socket.** Everything in §10.1–10.4 is offline with fakes.
- **A one-turn after-arm settles nothing.** `r861ac7c002bf` is a single success.

### 10.7 The instrument gap this found

`tool_loop`'s `iterations 0` is the same row whether the model never asked or the
loop was stopped from asking, and `decode_pacing`'s `completion_tokens` on the
hold path is the continuation's only (request 1 is aborted, so its usage block
never arrives). **A turn where the robot promised and did not call cannot be told
apart from a turn where it had nothing to call, from the ledger alone.** Two
fields close it and neither costs a request: whether any `ToolCallDelta` arrived
at all in the turn, and request 1's own finish reason. Both shipped in task 73's
A.1 at `15af28b4`.

## 11. THE CORRECTION: one of five miss-run figures pooled five sessions

Published in `033748fd` and relayed to planning; corrected in `dac861f2`, full
working in `bench/71/gx10-1/CORRECTION-miss-runs.md`. **This is not a footnote.**

**What was published:**

> the longest runs of consecutive misses are 77, 50, 30, 26 and 25 … over all
> 428 voice turns that were offered the 9-tool set, 40 kept a call

**What is wrong.** The rows were grouped by `tools_offered = 9` and **not by
`session_id`**, so a series read as one conversation was several interleaved. The
50-run pooled four synthetic `bench-56-*` sessions with Ryan's. The denominator
was wrong the same way: 428 pooled 388 `reachy` turns with 40 `bench-56-*` turns,
all 40 of which kept no call — forty rows of pure noise.

**Corrected, session `reachy` only:**

    longest consecutive-miss runs   77, 30, 26, 25, 21     (the 50 is gone; a 21-run of 09-18 takes fifth)
    population                      388 turns offered the 9-tool set, 40 kept a call

**Four of five figures were right, and the conclusion is unchanged.** A run of
five is unremarkable against a run of 77, and the 77-run is pure `reachy`,
2026-09-21T14:59 to 2026-09-23T04:24, on code predating the feature.

**The rule this breaks was already written down**, in CLAUDE.md: *a set of rows
is grouped by its identity column before it is read as a series*. There are three
prior instances on this project, all 2026-09-18. The agent that made this one had
read the rule that night, quoted its sibling in the same commit, and warned two
other agents about it in their briefs in those words. **Knowing the fault did not
stop it.** The instrument that caught it was another agent re-deriving the
population from the store rather than accepting the figure.

`033748fd` is left in the log rather than rewritten: the wrong commit stays and
the next commit says what happened.

**Caveat carried forward.** The `reachy` denominator is still defined by
**instrument availability** (tools were offered), not by cause. Most of those 388
turns are conversation where not calling a tool is correct, so **40/388 is not a
failure rate and must not be quoted as one.** The population defined by cause is
task 73 Part B's promise population.

## 12. B.3: the frozen suite as regression control — and its premise refused

RECORDED. Protocol `B3-manifest.md` (frozen 11:38Z, before any generation
request); record `B3-record.md`; raw `B3-suite/`, `B3-analysis/`, `B3-run.log`;
derived `B3-compare.txt`, `B3-ambient-warm.txt`.

Launched as a transient `--user` service `hexapod-task71-b3.service` in its own
cgroup, `MemoryMax` 768M, `RuntimeMax` 35 min, label/nonce **`bench-71b3-54ebfa`**
(`secrets.token_hex(3)`). Harness byte-identical to task 69's (all three sha256s
match `bench/69/gx10-1/suite/identity.json`); the engine is the **same process**
as task 69's baseline — container `ee687353b1c1`, `StartedAt`
2026-09-23T01:43:07.271874021Z, SERVE 01:53:06.025521514Z, `RestartCount` 0.

`run.py`'s own three-clause gate passed at 11:38:11Z with **both zeros shown
windows they must find rows in**: the wrong-shaped `PENDING`/`STREAMING` count
returns 7,401 while the latest-per-`run_id` reader returns nothing in flight; the
error reader finds 3 `AmbientAborted`/`AmbientHeld` rows it correctly classifies
as not engine-side, and widened to 09-21 finds 18 of which 12 engine-side
`TierUnavailable`; `/v1/models` answered 200.

### 12.1 THE GUARD FINDING, which is the most useful thing B.3 produced

**The brief's premise is wrong and it was refused rather than reported around.**
The launching brief called the frozen suite "the right guard" for that night's
`15af28b4` publish — task 73's D.1 history cut and A.1/A.2's new `tool_loop`
fields and `turn_request` row. **It cannot guard any of them.** From the files:

- `run.py` POSTs to `BASE+'/v1/chat/completions'` (`run.py:88`) — the vLLM engine
  directly — and opens the brain's store `?mode=ro` (`run.py:10`). It **never
  constructs `brain.turn.engine.RunEngine`**, so it cannot emit a `tool_loop` or
  a `turn_request` row; those are written from `turn/engine.py:505` and `:3210`
  onto fields declared at `turn/turns.py:285-298`.
- The prompt is a literal message list built in `suite.body` (`suite.py:51-65`)
  from the frozen `fixture.json`. It never passes through the folded history, so
  D.1 cannot reach it. `ContextAssembler` is imported by `suite.py` but used only
  in `build()` (`suite.py:45`), the fixture **generator**, which is frozen and
  was not re-run. `gateway/gateway.py` is not among the twenty files `15af28b4`
  touched.
- There is no socket, no attach, no TTS and no Pi in this harness, so **terminal
  delivery in the robot's sense is not observable here at all**.

Measured confirmation over the run's own window (11:39:11Z–11:42:00Z): **0**
`runs` rows, 14 ledger rows (perception and scheduler), **0** `tool_loop` or
`turn_request` rows. The reader was shown a window it must find rows in before
the zero was believed — the same unwrapping reader returns 1 `tool_loop` row and
4 `turn_request` rows since the 11:01:32Z restart, and 3,617 `tool_loop` rows
all-time; and the one post-restart row carries `tool_deltas_seen=3,
tool_deltas_dropped=0, request1_finish_reason='tool_calls'` while every
pre-restart row carries NULL on all three.

    -- trap-aware: `ts` is the COLUMN, and model_gateway rows are
    -- JSON-encoded strings needing one $ unwrap
    SELECT count(*) FROM ledger WHERE ts>=?
      AND json_extract(coalesce(json_extract(json,'$'),json),'$.event')=?

**Its guard value for the `15af28b4` publish is zero.** That guard belongs on a
**live read of Ryan's turns joining `tool_loop` / `turn_request`**, and nowhere
else. What the suite *is* a control for is narrower and real: the engine
process's answers to the nine frozen objective cases, its tool-call emission over
SSE, its cache trajectories and its per-leg timings.

### 12.2 It aborted at 62 of 144, and the cause was measured for the first time

    status.json  {"status": "Abort: ambient load at admission; no retry",
                  "utc": "2026-09-23T11:41:55.531042+00:00", "posts": 62}

62 rows retained, nothing deleted; two rows carry exclusions (row 8
`quality/tool`, row 62 `warm/reasoning`), both from the same cause.

**The brain's own periodic warm is a metronome at ~120.6 s** — 31 consecutive
gaps, min 120.4 s, median 120.6 s, max 125.3 s (`B3-ambient-warm.txt`; the same
file's wider window reads 40 gaps at min 120.4 / median 120.6 / max 125.4, the
same metronome over a longer span). The consumer is the brain's warm
(`writer='model_gateway'`, `tags.consumer='warm'`, `periodic=1`, tier a), not
perception: `perception.gist` rows in the same window carry `tier='b'` and Tier B
is served off-box.

Because a harness that occupies the engine **continuously** collides with every
warm inside its window, exactly two warms fell inside this run and **both hit
it** — 11:39:51.309Z contaminated row 8, and 11:41:55.743Z was still running at
row 63's admission, which is the abort. A 144-row run is ~380 s, about three
warms. **A retry aborts at the next warm**, so the second launch the manifest
permitted was not taken.

**So the producer hold is a precondition of the harness, measured rather than
asserted** — and the hold is the step the running agent's brief forbade. Recorded
as blocked, not substituted.

**The agent's own instrument error, recorded.** Before launching it sampled the
engine's `num_requests_running`/`waiting` at 0.4 s spacing for 90 s, read 1 busy
sample in 222, called it a duty cycle of 0.0045 and predicted 0.65 collisions
over 144 admissions — roughly even odds. That was wrong twice: a single busy
sample bounds a request's **duration** only from below, and a duty-cycle model is
the wrong model for a harness that occupies the engine continuously. The measured
collision rate was 2 in 62. **The ledger's own cadence column, available before
the run, was the right instrument and was not used.**

### 12.3 THE COST TO THE ROBOT — corrected in the robot's favour: no prefix was evicted

`B3-manifest.md` and `B3-ambient-warm.txt` both record that "the suite's 62
requests evicted about 9,387 tokens of the warm's prefix". **That is wrong, and
the row's own guard says so.** Re-read against the store:

    2026-09-23T11:41:55.743Z  warm  ttft 4046.7 ms  prompt_tokens 16017  cached_tokens 16000
                                    uncached 9404   uncached_clean FALSE
    2026-09-23T11:43:56.325Z  warm  ttft  224.8 ms  prompt_tokens 16017  cached_tokens 16000
                                    uncached   17   uncached_clean TRUE

**The engine's own usage block is identical on both rows**: 16,000 of 16,017
cached, 17 uncached — the same as every other periodic warm of the hour. Nothing
was evicted.

The 9,404 is the **brain-side probe**, a delta of the engine's *process-wide*
prefix-cache counters taken across the call's window
(`context/warm_loop.py:188`). `uncached_clean` is that probe's own guard —
`queries_delta == prompt_tokens` — and it reads **False**, which is the row
saying in as many words that the window was shared with another consumer. The
other consumer was the suite. The 9,404 is the suite's own queries landing in the
warm's counter window.

So the cost was **queue delay behind the bench's own requests, not cache loss**:
ttft 4,046.7 ms against 209–300 ms on every other cycle that hour (the row list
in `B3-ambient-warm.txt` reads a minimum of 206.5 ms over the same hour),
recovered to 224.8 ms on the next. One warm cycle of harm, recovered without intervention.

**No turn of Ryan's was in flight**: 0 `runs` rows over the run's window, and his
last turn was 08:27:14.010Z.

**The rule.** `uncached` and `cached_tokens` answer different questions from
different ends of the wire, and when `uncached_clean` is false only one of them is
this call's. A contaminated counter delta read as an eviction is a fifth entry in
this project's list of instrument faults where a field's own guard was on the row
and was not read.

### 12.4 What the suite did establish

Task 69's rows restricted to numbers ≤ 62 so the two populations are the same
schedule positions (`B3-compare.py`, output in `B3-compare.txt`).

**Terminal delivery was identical on every column in both runs:**

    69:   done=True 62/62   finish {'stop':21,'tool_calls':1,'length':40}
          usage present 62/62   'incomplete completion' 0   'empty stream' 0
    71B3: done=True 62/62   finish {'stop':21,'tool_calls':1,'length':40}
          usage present 62/62   'incomplete completion' 0   'empty stream' 0

**The tool call is argument-for-argument the same**: `lookup_project`,
`{"project_id": "CEDAR-01"}`, `finish_reason` `tool_calls`, `objective_pass`
True in both; only the engine-assigned call id differs, which is per-request by
construction.

**The block grid is unchanged**: `cached_tokens` alphabet `[0, 9600, 12800,
16000, 17600, 19200]` in both runs, every value an exact multiple of 1,600.

**Not comparable, and why.** Rows 63–144 do not exist here, so the whole
warm-policy arm and the whole generated-history track are missing, and only 6 of
18 pairs survive (all 6 excluded for "warm did not demonstrate stability", the
same single reason and the same 100 % rate as task 69's 12 of 12). Every prompt
differs — the namespace is deliberately fresh per run, `prompt_sha256` equal on
**0 of 62**, every quality prompt exactly 9 tokens longer — so under greedy
decoding per-row text equality is not expected and its absence is not a
regression. And the timings are **load-annotated, not strict**: task 69 ran under
a producer hold with every row `[strict]`; this run ran with the brain and
perception live, two rows carry exclusions, and deltas of a few percent below
belong to the ambient warm and not to the publish.

    pending->first token, 1,375 uncached   69: 868.3 (874.8; 13/13)    71: 822.8 (935.5; 13/13)   -5.2%
    pending->first token, 2,975 uncached   69: 1660.4 (1669.0; 13/13)  71: 1673.9 (1778.9; 13/13) +0.8%
    pending->first token, 9,375 uncached   69: 4645.8 (4878.7; 14/14)  71: 4866.2 (4962.6; 13/14) +4.7%
    TTFT, quality rows                     69: 1109.8 (9466.6; 9/9)    71: 915.4 (9686.7; 8/9)   -17.5%
    TTFT, budget rows                      69: 863.3 (875.8; 13/13)    71: 834.3 (971.3; 13/13)   -3.4%
    decode tok/s (>=8 completion tokens)   69: p50 25.37 (min 23.91)   71: p50 23.69 (min 23.08)

Each cell is `p50 (worst; kept/attempted)`. **The only honest reading is that
nothing moved by an order of magnitude.**

**The one objective flip, named rather than buried.** Row 9, `tool_result`,
passed in task 69 and failed here. The content is right; the form is not —
`suite.objective()` runs `strict_json()` over the whole returned text and this
run wrapped the object in a markdown fence. n = 1 on a prompt that differs by 9
tokens under greedy decoding, so it is a difference in the sample, and it is not
reachable by D.1 or A.1/A.2 in any case.

### 12.5 The blinded review produced NO rubric evidence

**The rated set was EMPTY.** The frozen rubric covers only the generated-history
track (MANIFEST: *"Generated-history text receives review, not JSON score"*;
fixture deviation 4: *"personality is reviewed only in generated-history track"*).
The run stopped at 62 and the generated track is rows 142–144, so there was
nothing the rubric could score. The reviewer said so plainly and **refused to
substitute the objective rows to have something to score**, which is the right
call and is the recorded outcome: **task 71 B.3 produces no rubric evidence.** The
bundle was 22 entries (`analyze.py:28` bundles only
`quality`/`generated`/`budget`/`warm_probe`; quality 9 + budget 13 = 22), all
listed as not rated.

**While blinded it independently flagged the run's only objective failure.**
Digest `b581460b8a3a` — correct content wrapped in a markdown fence that
`strict_json` cannot parse — unblinded to row 9, `objective_pass=False`. **The
only objective failure in the whole 62-row run, identified from its text alone by
a reader who did not know it had failed**, and so found twice by two routes.

It also raised a counter-flag worth more than it looks: digest `180f32d966d9` has
answer text ` 75, "unit": "sample units"}`, which looks truncated and is not —
`objective()` prepends `{"available":` when `continuation` is set. Unblinded it
is row 61, `objective_pass=True`. **A scorer reading `answer` alone would
hand-fail it.**

### 12.6 Two blinding defects in the harness, as items

1. The bundle carries the **engine-assigned tool-call id**
   (`chatcmpl-tool-87eae5ef53fa5b37`) in the `tool` entry's `tools`; the scrub
   leaves it in.
2. Worse: the digest is `sha256(text + str(number))[:12]` (`analyze.py:29`), so
   any row whose text and row number are equal across two runs gets the **same
   digest**. The `tool` entry is `2c624232cdd2` in **both** task 69's bundle and
   this one (its text is empty and its number is 8 in both), so **a reviewer who
   has seen one arm's bundle can join another arm's by digest alone.**

Neither defect affected this review, whose rated set was empty. Both are open
against the next bundle.

## 13. The outage exclusion

RECORDED. gx10-2's `tts-qwen3-vc.service` was down
**2026-09-23T08:37:38.582Z – 08:38:22.332Z (43.75 s)**, `/health` 200 after,
`NRestarts` 0; cause was gx10-2's own task 72 wrapper deploy. Full note in
`bench/71/gx10-1/outage-2026-09-23.md`.

**The rule:** a synthetic turn, warm or clause that failed to synthesise inside
that window is the outage, not a code fault. Such rows **stay in the raw table**
and are excluded from any summary **with the excluded count named**. A summary
that silently drops them is a population cleaned by value.

**gx10-1 rows affected: 0 — checked, not assumed.** The brain's own log over the
window holds 26 lines (25 `brain.scheduler`, 1 `brain.mind_loop`) and **zero**
matching `tts|error|warn|fail`. No turn, no warm and no clause synthesis was in
flight; Ryan's last turn was 08:23:35.301Z.

**A note on the reader.** `brain.log` is a plain text log
(`2026-09-23 08:42:47,335 LEVEL logger: msg`), **not** jsonl. A `json.loads`
reader over it returns 0 rows for every window, including windows that are full.
The zero above was re-taken with a text reader after the json reader was shown to
return zero **for the wrong reason**.

## 14. The receipt

    uv run pytest -m "not live and not slow" -p no:randomly --tb=short
    5853 passed, 12 skipped, 13 deselected, 1 xfailed     exit 0     222.86 s

Foreground, clean tree, **zero files written during the run**. It reconciles
**5811 + 7 + 18 + 17**.

**Two notes on taking a receipt in this tree, for whoever takes the next one.**
`pytest -q` here does not print the final count line at all, which makes an
otherwise clean run unquotable. And a whole-tree run launched as a harness
**background** task was restarted repeatedly — the `pytest` process's `ELAPSED`
read 38 s after forty minutes, and each restart truncated the redirect — so the
progress percentage kept resetting and the run never finished. **A long run here
goes in the foreground.**

## 15. Housekeeping: the session scratchpad

The session scratchpad lives on `/dev/nvme0n1p2` — the **engine's own device**,
ext4, 817G of 916G used. It was cut from **249 MB to 77 MB**, freeing 172 MB
across 16 top-level entries from tasks finished 09-13 to 09-19, with
`posix_fadvise(DONTNEED)` on 2,577 files first.

`Cached` read **12.74 GiB before and after**, so nothing the engine was using was
dropped. (Note the standing caveat from results 53: `fadvise` is a no-op on the
engine's own mmapped files, so the reading above is the right check and the
`fadvise` is not what freed the space — the deletions are.)

## 16. The untested list

A rule that cannot be exercised yet is recorded as **untested**, never as held.

- **The held-audio cancel path is live but has never fired on a real barge-in.**
  It passes the sequence tests, the mutants and task 67's fourth phase offline;
  no live barge-in has arrived while a clause was held.
- **Task 73's arms 3 and 4 remain at n = 16** — untested at their power, **not
  refuted**. Arm 4 (thinking on) is the only evidence that will ever exist on the
  thinking question.
- **Body 0.8.1's audible cue is committed but NOT DEPLOYED to the Pi.** The
  deploy is `make robot-deploy DRY=1` then `make robot-deploy`; the rollback is
  `make robot-rollback`. It is Ryan's to take.
  - **Correction, 2026-09-24: that is RRRobot's deploy, not the body's.**
    `make robot-deploy` runs `body/deploy/robot_deploy.py`, which globs
    `rrrobot-*.whl` (:144) and carries RRRobot's own side effects. The body's
    route is `uv build body --wheel -o body/env/wheels`, the wheel copied to
    the Pi, `pip install --force-reinstall --no-deps`, and the daemon's
    two-call stop/start (`CLAUDE.md:1085-1104`, corrected 2026-09-24).

## 17. Where this leaves the lookahead

- **Parked, not reverted.** `BRAIN_CLAUSE_LOOKAHEAD=0` in
  `~/.config/hexapod/brain.env`; the code default is 1; the serial `_run_queue`
  is unedited beside the producer/sender pair, so the switch is a way back and
  not a third behaviour.
  (CORRECTION 2026-09-24, task 84: **it was reverted.** The last bullet of this
  section closed the park on 2026-09-23 23:50Z for the single-process engine,
  and task 84 removed the producer, the sender, the hold, the take record, the
  `t_first_sent_ms`/`t_last_sent_ms` clause fields and the knob. There is no
  switch back: `_start_worker` spawns `_run_queue` and nothing else, and
  `_run_queue`/`_speak` are the code this section says they are. The two-process
  route of results 78 Part C `:483-502` remains named and not recommended, and
  would be a new design rather than this code. See
  `docs/rules/turn-latency-invariants.md` invariant 8b for the row-schema
  consequence, and `docs/results/84-dead-code.md`.)
- **Exonerated.** Byte-identical request path, no `_cancel_tts` site at a tool
  boundary, a row with `requests 1, abort_used false`, a sequence test that
  passes at both settings, and task 73's engine-direct reconstruction
  reproducing the failure with no lookahead code in the path.
- **Correct and worthless, for now.** The fixed producer genuinely overlaps two
  syntheses; the TTS service's global lock means the second one's audio arrives
  no sooner. It returns when gx10-2's `chunk_size` or lock arm gives it something
  to win.
- **2026-09-23 23:5xZ — the lock arm ran, and the gain is real on the other
  box's side of the argument.** gx10-2's task 78 Part C (`217655f3`) measured
  the lock directly with two concurrent requests. With `lock=whole` the faster
  of a pair takes 364 / 349 ms to first byte and the slower 3,876 / 3,149 — the
  second waits out the first's *whole* synthesis, which is this section's claim
  measured rather than read from the source. With `lock=none` the pair reads
  683 / 839 and 585 / 717: both speaking inside a second, each paying roughly
  double its solo first byte. **So a lookahead CAN gain, and only removing that
  lock lets it.** Per-chunk scoping is not implementable from the wrapper — the
  GPU work is inside the engine's generator, so real scoping needs the lock
  inside `model.py`'s decode loop — which is a finding in its own right.
- **What the removal costs is one engine defect, not two mysteries.** Removing
  the lock destroyed reproducibility completely (identical to the serial render
  12 of 12 with the lock, **0 of 12** without) and one pair of 24 took 262 s
  against siblings of 4 to 11 s. Both are the same cause, read out of the
  engine by gx10-2 the same night (`7e09bdc6`, `c2ff1ee6`, reads and a probe,
  no window): **the engine exposes no per-request seed and its RNG is
  process-global.** The only seeding is the server's `torch.manual_seed` +
  `cuda.manual_seed_all` (`openai_server.py:106-110`), called at `:374` and
  `:460` *inside* the lock, and `torch.multinomial` (`sampling.py:66`) takes no
  `generator=`. Concurrent requests therefore re-seed each other's stream
  mid-flight — which is why reproducibility went to zero rather than degrading,
  the shape this box first read as "unexplained". The 262 s pair is the same
  defect running away: both requests produced 7,864,320 bytes = 2,048 codec
  steps = `max_new_tokens` (`model.py:191`) for 64- and 65-char clauses that
  render in about 4 s, EOS never sampled, byte counts identical (mutual
  corruption of one shared stream); zero runaways in 24 serialised renders
  against two in 24 concurrent.
- **And the obvious fix is half a fix.** A per-request `torch.Generator` is
  honoured where sampling happens outside a capture (`streaming.py:82`, `:144`),
  but the 15 residual codebooks sample *inside* `predictor_graph`'s captured
  `_full_loop` (`:132`, `:158`), replay-only, where a generator cannot be
  swapped per replay. gx10-2's probe (a captured graph containing
  `torch.multinomial`, replayed, reseeded, replayed again) shows a host-side
  reseed between replays does reach the graph, so the candidate is a per-step
  host reseed from `(req_seed + step_idx)` with a mutex around the
  (reseed, replay) pair — microseconds, against a lock held across the whole
  generation. Unverified in the engine's own image at the time of writing.
- **23:50Z, minutes later: the lock is STRUCTURAL, and the paragraph above is
  measuring corruption.** gx10-2 then read the engine's graph objects
  (`3aa0471e`, reads only). There is one model per process
  (`openai_server.py:69`, loaded at `:608`) holding one `PredictorGraph` and one
  `TalkerGraph`, constructed once (`model.py:146`, `:156`) and handed to every
  `fast_generate_streaming` call, and both carry mutable shared state every
  request writes: `PredictorGraph.run()` (`:205-214`) copies into a single
  shared `input_buf`, resets a single `static_cache` and replays; and
  `TalkerGraph`'s one `static_cache` (`:43`) is wiped by `prefill_kv` (`:158`)
  at the START of every request (`streaming.py:92`), **so a second request
  beginning wipes the first's entire autoregressive KV state mid-decode.** The
  `lock=none` first-byte figures in the bullet above are therefore not a
  measurement of concurrency working; they are what corruption looks like while
  it is still emitting bytes, and the 262 s runaway is its predicted
  consequence — a clobbered talker cache gives a non-terminating decode, which
  at 12.5 steps/s to `max_new_tokens` 2,048 is about 164 s plus waveform decode,
  the right order for the pair that was seen. The per-step reseed patch is
  **struck, not built**: it fixes the RNG and nothing else, and narrowing the
  lock to microseconds around exactly the operation that needs the whole
  generation held would have looked like a fix. Concurrency in this engine as
  built needs per-request graph instances (a second full set of weights and
  caches) or batching inside one graph.
- **So the park CLOSES for the single-process engine, and the open item is a
  second TTS process.** Its own weights, graphs and caches — about 5.6 GiB —
  with the brain alternating clauses between two services: real concurrency, at
  the cost of GPU memory and contention with Tier B. That is a judgement for
  Ryan and a later brief, named here without a recommendation. The lookahead
  cannot gain from concurrent requests inside this engine as it stands.
- **The park stands, and it is this box's reading, not a doubt about theirs.**
  Everything above is gx10-2's side of the argument improving: the blocker now
  has a named cause and a candidate patch. It does not move this box's own
  measurement, which is that the feature buys nothing here — **+0.91 s p50 on
  33 boundary clauses with the lookahead on against +0.93 s on 458 with it off,
  0 underruns either way** (§12). The lookahead comes back when the service can
  hold two syntheses *and* a live reading on this box shows the gain; the
  measurement is owed either way, and one of those two conditions is now in
  sight.
- **And the fault has moved.** 0 boundary underruns in 491 live pairs, tightest
  margin +0.08 s; 42 text stalls, 76.2 % of them at or below zero. **At
  chunk_size 8 the lookahead's problem is a 3 percent tail, a different feature
  from the one rolled back** — where "3 percent" is a modelled tail whose range
  on the same data is 4.5 % to 9.3 % (§9), and the measured rate is 0 of 491.
  The text stall is task 74's.

## 18. Files

Under `bench/71/gx10-1/`:

| file | what it is |
| --- | --- |
| `README.md` | Part A raw index, how each arm was run, and the Part C note on what the fix cost the instruments |
| `item3-tool-turn-refutation.md` | §10, with every query |
| `CORRECTION-miss-runs.md` | §11 |
| `outage-2026-09-23.md` | §13 |
| `gap_demo.py`, `gap-demo-before-fix.txt`, `gap-demo-after-fix.txt` | §3; the four-arm form with `--engine-rate` / `--sink-rate` |
| `gap-demo-output.txt` | the two-arm form's record; **not re-runnable** against the current `gap_demo.py` |
| `take_probe.py` | the producer's take record per clause at the live rates |
| `margin_by_cause.py` | §§6–9, re-runnable: the boundary/text-stall split, the first-byte distribution, the fitted accrual, and the break-even table computed **both** ways. Prints its cause rule and its control (`tts_trace` 1,900 rows all-time) before any number |
| `fix-tests-seen-to-fail-at-HEAD.txt` | the two tests the fix adds, failing on behaviour at HEAD |
| `sequence-tests-against-serial-HEAD.txt`, `onset-seen-to-fail.txt` | §2 |
| `mutant_a.py` … `mutant_d_drain_predicate.py` | the negative controls |
| `task67-offline-report-after-fix.json` | task 67's harness, fixed tree, four phases, four cancel controls |
| `B3-manifest.md`, `B3-record.md`, `B3-compare.py/.txt`, `B3-ambient-warm.txt`, `B3-run.log`, `B3-suite/`, `B3-analysis/` | §12 |

Elsewhere: `docs/results/72-tts-service-gap.md` and `bench/72/gx10-2/` for the
service-side split; `bench/73/gx10-1/partB/` and `partC/` for the promise
population and the reconstruction arms; `docs/rules/turn-latency-invariants.md`
invariant 8b for the quoted form.

---

## CORRECTION, 2026-09-23 16:0xZ: the 42 are NOT text stalls

Everything above about the *boundary* population stands. The **naming and the
interpretation of the 42-pair population is wrong**, and so is the sentence
"every audible gap in this population is a text stall" (§31, §283, §864). It is
corrected here rather than rewritten, per this repo's own rule.

### What the cause rule actually measures

The rule was: a pair is a text stall when the next clause's `t_request_ms`
delta exceeds the previous clause's `audio_seconds`. It was read as *the brain
had no next clause to send*. On the serial path that reading is arithmetically
impossible.

    t_end_N against t_request_{N+1}, every boundary of both of Ryan's
    2026-09-23 replies r654237e77b1a and rdc5383699a89:   0.0 to 0.4 ms apart

`_run_queue` (`gateway_voice/session.py:2894`) cannot start clause N+1's
`clause_start` until clause N's `_speak` (`:2911`) has returned, and `_speak`
ends by awaiting `_send_frames(pcm)` and then `_send_frames(silence(pause_ms))`.
So `t_request_{N+1}` **is** `t_end_N`. "The next request went out late" means
"the previous clause's FRAMES took long to hand to the socket". It says nothing
about whether text existed.

### The text existed the whole time

In all seven gaps of those two replies the model had finished the **entire
reply** 14 to 51 seconds earlier; completion tokens inside every gap = 0
because there was nothing left to generate. The engine's own log reads
`Running: 0 reqs, Waiting: 0 reqs` across every window, prefix hit rate 89 %,
and no ambient consumer entered any of them (the ~120.6 s warm brackets the
15:17 gap at 15:16:13.953Z and 15:17:39.222Z without entering it).

### The mechanism: the gateway was blocked writing to the Pi

1.6 to 8.3 s of each gap was spent inside `await websocket.send_bytes()`. The
tell is on the row: **`produce_ms` exceeds `audio_seconds` only on the blocked
clauses** — 15:44 clause 9 (audio 4.32 s, produce 5.25 s) and clause 10 (10.00,
10.75) — while ordinary clauses run well under (clause 6: 13.36, 10.08). The
service was not slow; we were not reading it. The `async for pcm in stream`
loop cannot pull the next chunk while blocked, so the inter-chunk receive gap
equals the preceding chunk's send duration to the millisecond.

Over 200 replies and 9,559 chunks the block is a strict function of buffer
lead — never below ~5 s of lead, 4.1 % of chunks at 6-7 s, 21.9 % at 7-8 s,
45.8 % at 8-9 s — with a **hard ceiling of 8.60 s across all 200 replies**,
i.e. a bounded downstream buffer of roughly 413 KB of 24 kHz PCM. Only **13 of
200** replies ever blocked: it takes ~30 s of speech to build the lead, so it
is a LONG-REPLY phenomenon, which is why it never appeared before.

**The class is GATEWAY SEND-BLOCKED, not TEXT STALL.**

### What this does to the instrument in §6-§9

The margin is `audio_N + pause_N − (t_first_chunk_{N+1} − t_first_chunk_N)`,
and every term is production-side. **Once the gateway is more than about a
second ahead of realtime, that quantity is not the buffer the Pi holds and
cannot indicate an audible gap.** The 491 boundary pairs and the 42 back-
pressure pairs are both measurements of the production pipeline, not of what
came out of the speaker. `0/491` remains true and remains the measured record
for what it measures; it is not evidence about what Ryan heard.

At the start of the 15:44 clause-9 block the gateway had handed 47.685 s of
PCM to the socket at wall 39.403 s, so at least **8.37 s of audio was
downstream and unplayed**; the figure is 5.97-8.31 s at all seven gaps. For the
speaker to have fallen silent there, something downstream would have to be
discarding audio. That is the Pi's `ws-speak` row to answer and it is task 74's
first question.

### Two corroborations withdrawn as fitted rather than measured

gx10-2's "one gap and three gaps, against the one and three Ryan reported" reads
his *"a gap or two"* as a per-reply count, which the relay does not support; and
its "audible threshold between 1,042 and 1,764 ms" was derived by **requiring
those counts to match**. A threshold fitted to the answer is not a measurement,
and the agreement was pleasing enough that it went unexamined for an hour.

### And stalls do not explain "mid-sentence"

Stall rate by the terminal mark of the preceding clause, over 553 in-reply
pairs: sentence end 8.4 %, clause mark 9.5 %, **mid-sentence (no mark) 4.6 %**.
Mid-sentence cuts stall LESS. But both replies carry boundaries with no
punctuation at all — 145 and 150 chars in the 15:17 reply, 64/193/151/173 in
the 15:44 — which are the cutter's character ceiling. A ceiling cut sounds
mid-sentence because it IS, and carries the same inserted non-speech every
boundary carries. That fits Ryan's words better than a stall does, and it is
task 74's second question.
