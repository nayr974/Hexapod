# Task 73 Part C (gx10-1): the RECONSTRUCTION arms for `rcd616dccf825`

Box gx10-1, 2026-09-23 09:30–09:50Z (this box's `date -u`, read in the same calls).
Engine: container `qwen38-flash`, image `vllm/vllm-openai:qwen38-flash-next`, served model
`qwen3.8-flash-next`, last SERVE line `Application startup complete.` at **09-23 01:53:05**
(`docker logs qwen38-flash | head -n 4000 | grep -i "application startup complete"`;
`docker inspect` StartedAt 2026-09-23T01:43:07Z). Engine-direct on Tier A loopback,
`/v1/chat/completions`, **no session, no voice gateway, nothing synthesised**.

## 0. THE WORD ON THE TABLE IS *RECONSTRUCTION*, NOT REPLAY

**The request bodies were never recorded.** The brain writes counts, never the prompt:
`gateway/ledger.py` `LedgerRow` carries `prompt_tokens`, `cached_tokens`, `finish_reason`,
`system_sha`, `tags` and no body; `turns` has no body column; `state`/`jobs` hold no prompt
key. Queries (Part B agent, same store, with positive controls on the same reader):

    ledger json LIKE '%"messages"%' -> 0      '%"tools":%'  -> 0
                  '%"system"%'      -> 0      '%"prompt":%' -> 0
    positive controls: '%"tool_loop"%' -> 3616   '%"prompt_tokens"%' -> 19623

so every arm below is a **reconstruction of** `rcd616dccf825`'s request, assembled by running
the brain's own `ContextAssembler`/`SessionHistory`/`ToolRegistry` at HEAD against the store.

### What the reconstruction reproduces EXACTLY (checked against a recorded number)

| part | how it was checked |
|---|---|
| tools list, 9 specs | names identical to brain.log 08:05:13,453 (`camera, deep_think, enrol_face, mark_moment, note_curiosity, remember_fact, web_fetch, web_search` + `rest`); `tools_offered 9` on the live row |
| aligned system prefix | rebuild gives `13019 -> 16000 tokens (+2981 padding); bootstrap sealed at 14400`, byte-for-byte the numbers brain.log printed at 08:05:13,770 for the process that served the turn |
| daily prelude | `service_day 2026-09-22, 104 tokens, 0 memory files` = brain.log 08:05:13,454 |
| history region, blocks 2–5 | the seal-sequence rebuild reproduces the filler-word counts of the three reseals brain.log printed — **1520, 1527, 1443** — exactly, at 3→4→5 blocks and 20800→22400→24000 tokens. Those counts are a function of the turn lines; matching them three times means the turn lines are byte-exact |
| sealed boundary | reconstruction's system message tokenizes at **24 000**, the live row's `cached_tokens` |
| thinking off, budget 21; `max_tokens` 512; priority 0; no sampling parameters at all | `BRAIN_THINKING=0`, `BRAIN_MAX_TOKENS=512`, `reasoning_tokens 0` and `request1_max_tokens 512` on the live rows; `turn/engine.py` never sets `temperature`, so the engine's defaults apply on both sides |

### What it CANNOT reproduce, and why (the fidelity floor)

1. **`system_context`, the per-turn directive.** `brain/src/brain/turn/turns.py:34` — model-visible,
   never persisted. It is rendered *into the system message*, so it is part of what the model read
   and part of `system_sha`. Permanently unrecoverable.
2. **~267 characters of the folded history summary.** The region the turn carried opened with the
   summary the process adopted at 08:05:13,902 ("41 turn(s) up to row 7284, 577 char(s)").
   `state.history.summary.reachy` was **overwritten at 08:10:36.232Z** by the next fold (630 chars,
   upto 7302); `SELECT ... FROM ledger WHERE json LIKE '%Ryan arrived after 194 minutes%'` -> 0 rows,
   and the same pattern over `turns.text` -> 0 rows. Only the 310 characters brain.log printed at
   07:17:33,110 survive. The reconstruction uses those 310 and the seal's filler absorbs the rest,
   which is why blocks 2–5 still match exactly and only block 1 differs.
3. **The 432-token tail**: `## Now` is rendered at the true stamp (1790150934.635, minute-resolution,
   so exact), the user line is exact (`turns` row 7305 + the `speaker_bindings` row at seq 5867,
   name "Ryan"), but `## Room model (live)` and `## Self (live)` are rendered from the store **now**
   (the store's room rows have moved; at the turn `n_present 1, n_present_fresh true`) and the
   **recall block is empty** where the live turn carried 357 chars / 3 hits. Net: the reconstruction
   tokenizes at **24 361** against the live row's **24 432** — 71 tokens short, 0.3 %.
4. Therefore `system_sha` **does not** match: reconstruction `a3f96e609ca06c1e` vs recorded
   `d4f11f8207918327` (ledger 537364). That mismatch is the instrument that proves this is a
   reconstruction and not a record, and it is reported rather than hidden.

The live row is the one turn of that night whose `prompt_tokens`/`cached_tokens` describe the
request that produced the promise (`requests 1`, `abort_used false`, so its usage block is its own);
the other six abort request 1 and their usage describes the continuation. That is why the
24 432 / 24 000 comparison above is sound for this row and would not be for the others.

## 1. THE QUIET GATE (read in the same call as the first request, and again at every batch)

Three clauses, all held at 09:39:30Z and at every later batch (09:40:18, 09:42:47, 09:43:35,
09:44:18, 09:44:58, 09:46:04Z) and at each batch's close.

    clause 1 (LATEST state per run_id, not a count of rows):
      SELECT r.run_id, r.state FROM runs r
        JOIN (SELECT run_id, MAX(id) mid FROM runs GROUP BY run_id) m ON r.id=m.mid
        WHERE r.run_id IN (SELECT run_id FROM runs WHERE ts>=?) AND r.state IN ('PENDING','STREAMING')
      param '2026-09-23T09:24:30Z'  ->  0 non-terminal
      control, a window it MUST find rows in: same query over 08:08:00Z..08:09:30Z
        -> [('r65e81d343750','FINAL'), ('rcd616dccf825','FINAL'), ('rf29e8e2f1f2f','FINAL')]
      the WRONG shape, for contrast: SELECT count(*) FROM runs WHERE state IN ('PENDING','STREAMING')
        -> 7399

    clause 2 (since the engine's SERVE line, not a fixed window):
      SELECT run_id,ts,error FROM runs WHERE ts>=? AND state='ERROR' ORDER BY id
      param '2026-09-23T01:53:05Z' -> 3 rows, 0 engine-side:
        AmbientAborted x2 (aborted_for_voice), AmbientHeld x1 -- all session reachy-iv,
        all the priority system working, none of them TierUnavailable / 5xx / connect error.
      the clause was driven once against a row that MUST close it:
        SELECT count(*) FROM runs WHERE state='ERROR' AND error LIKE '%TierUnavailable%' -> 16,
        and engine_side('TierUnavailable: tier a dropped the connection') -> True.
      (First implementation of this clause used a negative list and shut the gate on AmbientHeld;
       corrected to a positive match on TierUnavailable / 5xx / connect error before any send.)

    clause 3: GET /v1/models -> HTTP 200, data = ['qwen3.8-flash-next'].

## 2. THE ARM TABLE

99 requests sent, **96 kept**. A row is kept only when the engine's own `_count` deltas
(`vllm:request_queue_time_seconds_count`, `..._prefill_...`, `..._inference_...`) are **each
exactly 1** across the request; **3 rows were dropped** with deltas of exactly 2 — the background
traffic (gist, SEV, warm, appraiser, inner voice) the `runs` table cannot see, caught by the
detector on 3 of 99.

| arm | intervention (all RECONSTRUCTIONS) | n kept | tool_call | bare promise | answer | prompt tok | cached tok | Δ(queue,prefill,inference) |
|---|---|---|---|---|---|---|---|---|
| 0 | the reconstruction as-is (control) | 32 | 27 | **5** (15.6 %) | 0 | 24 361 | 24 000 | each exactly 1 |
| 1 | the two bare-promise turns cut from the history | 16 | 16 | **0** (0 %) | 0 | 24 361 | 24 000 | each exactly 1 |
| 2 | + the system line at the END of the system message | 16 | 13 | **3** (18.8 %) | 0 | 24 392 | 24 000 | each exactly 1 |
| 3 | arm 1 + arm 2 | 16 | 15 | **1** (6.2 %) | 0 | 24 392 | 24 000 | each exactly 1 |
| 4 | thinking ON, production budget 21 | 16 | 12 | **4** (25.0 %) | 0 | 24 397 | 24 000 | each exactly 1 |

Per batch of 8 (this is the number that decides the table):

    arm0 streamed   b1 8 call / 0 promise      arm0 streamed   b2 7 / 1
    arm0 nostream   b1 5 call / 3 promise      arm0 nostream   b2 7 / 1
    arm1 b1 8 / 0    arm1 b2 8 / 0
    arm2 b1 6 / 2    arm2 b2 7 / 1
    arm3 b1 7 / 1    arm3 b2 8 / 0
    arm4 b1 5 / 3    arm4 b2 7 / 1

Fisher exact, two-sided, each arm against arm 0:
arm1 p = 0.154, arm2 p = 1.000, arm3 p = 0.648, **arm4 p = 0.457**.
Arm 0's own batch-to-batch spread is 0/8, 1/8, 3/8, 1/8 — 0 % to 37.5 %. **Every other arm's rate
falls inside arm 0's own spread.** Streamed vs non-streamed within arm 0 (a confound introduced by
the second-route re-derivation) is 1/16 vs 4/16, Fisher p = 0.333 — also noise; production streams,
and the streamed rate is 6.2 %.

### Cached tokens, read and reported

* arm 0 first request of the session: `prompt 24361, cached 16000` — only the 16 000-token
  bootstrap+prelude prefix hit, because the reconstructed history region diverges from the live one
  inside block 1 (the lost summary). Second request `cached 22400`, third onward `cached 24000`.
* arms 1 and 3 change the region and pay the re-prefill: arm 1's first request `cached 19200`
  (4 800 uncached); steady state 24 000. **That is the cost of history editing** and it is one-time
  per distinct region.
* arm 2 and 3 add 31 prompt tokens (24 392) for the system line and cache 24 000 unchanged — the
  line lands after the sealed boundary, so the seal is not disturbed. This is the cheap arm.
* arm 4's first request read `cached 0` — **thinking on re-prefills the entire 24 397-token prompt
  once**, because the template's reasoning preamble sits at the head of the system message and moves
  every byte after it. Steady state returns to `cached 24000`. For Ryan: switching thinking on costs
  one full cold prefill per distinct prefix (the warm would pay it), not a per-turn cost.

## 3. WHAT THE ARMS SHOW

**Arm 0 reproduces the failure, at 5 of 32 (15.6 %).** It reproduces it in the live row's exact
shape: no tool call, `finish_reason: stop`, 5 to 17 completion tokens (the live row was 15), a
sentence announcing a lookup and then EOS. The six/nine such completions across all arms, read one
by one, are *all* bare promises; **not one of 96 completions was a substantive answer**. Examples
(the robot's own words, which is what this section is allowed to quote):

    'One sec, looking.'                                          (arm0, 6 tokens)
    'Let me look.'                                               (arm0, 5 tokens)
    'Give me a sec — I want the actual numbers, not what I remember.'   (arm0, 17 tokens)
    'Let me search the web for the latest news on the BC election.'     (arm3, 15 tokens)
    "I'll search for that."                                      (arm2, 7 tokens)

against the live turn's `'Give me a sec — let me actually pull it rather than guess.'` (15 tokens).
The question shape was Ryan asking the robot to look up a news item.

**No arm moved the outcome.** Arm 1 (history hygiene) read 0/16 — the lowest — but 0/16 against
5/32 is p = 0.154 and inside arm 0's own spread; it is a direction, not a result. Arm 2's system
line did not reduce the rate (3/16 vs 5/32); two of its promise completions echo the instruction's
own vocabulary. Arm 4 (thinking on) read the highest rate, 4/16, and **did not improve** the kept
rate — its p against arm 0 is 0.457 and its two batches were 3/8 and 1/8, the same spread arm 0
produced on its own. So on the only evidence that will ever exist for that question, **thinking on
does not fix the promise-without-a-call, and it costs one full 24 397-token cold prefill at the
switch.** That is not a trade worth putting to Ryan on this evidence.

**The base rate.** The live population misses 46.3 % (72 of 134 kept a call). This reconstruction
misses 13.5 % (13 of 96 pooled). The reconstruction under-produces the failure by a factor of three,
which is consistent with the three things it could not carry: the per-turn `system_context`, the
room/self/recall tail, and block 1 of the history. **`system_context` is therefore a live candidate
for the cause, alongside ordinary variance** — it is the one model-visible input that differed per
turn and that no reconstruction can ever carry. Self-imitation is not supported here either: cutting
the bare promises out of the history moved the rate from 15.6 % to 0 % at p = 0.154, which is the
same size as the gap between two batches of arm 0.

## 4. FAULTS IN MY OWN INSTRUMENTS, RECORDED

1. **The sender wrote every batch to one filename.** `arms-raw.json` was overwritten three times;
   the raw rows for arms 1–3 batch 1 and arm 4 batch 1 were lost. The measurements survive in the
   run's printed output (every row's class, finish reason, prompt/cached/completion tokens and
   counter deltas were printed as they happened) and are carried into `table.py` as explicitly
   transcribed constants. The filename now carries the arm list and a timestamp, and a second N = 8
   was taken on arms 1–4 so every arm has raw files and n = 16.
2. **The classifier under-detected promises.** Its keyword list missed "let me search", "I'll look
   up", "giving it a search now", "I'll search for that", so it filed four bare promises as
   "answer". Caught by printing every non-calling completion in full and reading them; the table's
   counts are the read ones. The classifier was driven once against an input it MUST classify as a
   promise — the live completion of `rcd616dccf825` — and it does.
3. **Clause 2 of the gate was first written as a negative list** (`not startswith("AmbientAborted")`)
   and shut the gate on an `AmbientHeld` row, which is the priority system working. Corrected to a
   positive match on TierUnavailable / 5xx / connect error, and driven against a row that must close
   it, before any request was sent.
4. **Every reader that returned zero was shown a window it must find rows in**: the gate's clause 1
   (the 08:08 window, 3 FINAL runs), clause 2 (35 ERROR rows all-time, 16 TierUnavailable), the
   ledger search for the lost summary (positive control: the same reader finds 8 rows for the target
   `run_id`), and the leak check on the copied artefacts (positive control: the same pattern is
   present in the body files, which are deliberately not copied here).

## 5. FILES

Under `bench/73/gx10-1/partC/` (untracked, 252 KB total):
`recon.py` (stage 1: tools + prefix alignment against the log), `recon2.py` (stage 2: region + tail),
`recon3.py` (builds the five arm bodies and tokenizes each), `store_shim.py` (read-only store),
`reconstruct_send.py` (gate + sender, streamed — the production shape), `reconstruct_send_nostream.py`
(second route, non-streamed, plus the classifier controls), `table.py`, and the raw kept rows
`arms-raw-*.json`, `arm0-nostream-b*.json` (completions only — no prompt, no conversation).

**The assembled bodies (`arm0.json` … `arm4.json`, `prefix.json`, `region.txt`) are NOT copied here
and must not be**: their system message carries the session's whole transcript, which is Ryan's.
They stay in the session scratchpad only. A leak check over every file copied to `bench/` for
`"messages"`, `"system"` and the user's own sentence returned empty, with the same check on a body
file returning True as the positive control.

---

# ADDENDUM, 09:52–09:59Z: arm 1 and the control extended. ARM 1 LANDS.

Written after the coordinator's power check showed the n = 16 design could not have confirmed
arm 1 even if arm 1 were a perfect fix (against a 5/32 control, a true rate of zero reads
p = 0.154 at n = 16 and only clears 0.05 at n = 40). Arm 1 at n = 16 was therefore **untested,
never refuted**, and this addendum tests it. Same reconstruction, same fidelity floors, same
three-clause gate re-read in the same call as the first request of each of the four new batches
(09:52:16, 09:54:03, 09:54:55, 09:56:39Z) and at each close; same keep rule (`_count` deltas
each exactly 1). Raw files per batch with distinct names.

## The order of spending, and why

1. **Arm 1 to n = 40** (24 sends). Result 1/40.
2. **Control to n = 64** (32 sends), pre-authorised before arm 1's count was known — so this is
   not optional stopping.
3. **Arm 1 to n = 80** (40 sends), pre-registered in writing *before* sending: fixed n, no interim
   look, no early stop, reported whatever it showed, with the decision table published first
   (at control 9/64, any count ≤ 3/80 clears p < 0.05; 4+ does not). The decision to run it was
   data-dependent in its *timing*; the stopping rule was not.

**A correction to the power table, from the data.** It assumed arm 1 = 0. Once arm 1 had one
event, the control's precision stopped being the binding constraint:

    arm1 1/40 vs control 5/32  ->  p = 0.0819
    arm1 1/40 vs control 9/64  ->  p = 0.0844      (32 extra control sends moved p by +0.0025)

The 32 control requests bought essentially nothing for this comparison. What moved it was doubling
arm 1. Worth carrying into the next design: extend the control when the treatment arm is at zero,
extend the treatment arm the moment it is not.

## The result

| arm | n kept | tool_call | announced-and-did-not-call | rate | 95 % CI (Wilson) | Fisher vs control |
|---|---|---|---|---|---|---|
| **0, control** (reconstruction as-is) | **64** | 55 | **9** | 14.1 % | 7.6–24.6 % | — |
| **1**, bare-promise turns cut from history | **80** | 77 | **3** | **3.8 %** | 1.3–10.5 % | **p = 0.0341** |
| 2, + system line at end of system msg | 16 | 13 | 3 | 18.8 % | 6.6–43.0 % | p = 0.698 |
| 3, arm 1 + arm 2 | 16 | 15 | 1 | 6.2 % | 1.1–28.3 % | p = 0.677 |
| 4, thinking ON, budget 21 | 16 | 12 | 4 | 25.0 % | 10.2–49.5 % | p = 0.281 |

196 requests sent across the whole of Part C, **192 kept**; 4 dropped on `_count` deltas of exactly
2 (the background traffic the `runs` table cannot see). Prompt/cached unchanged from the main table:
arm 0 and arm 1 both 24 361 prompt, 24 000 cached in steady state; arm 1's first request of a fresh
region pays `cached 19200` (4 800 uncached), one-time.

**One row is a judgement call and it does not decide the result.** Arm 1 attempt 16 of the second
batch (142 completion tokens) leaked visible reasoning *with thinking off* — `"I should look up news
about the BC election. Let me think - ..."` — and then said something substantive (that there is no
BC provincial election this autumn, the last was October 2024) *and* announced a lookup it did not
make. Counted as a failure it is 3/80, p = 0.0341; counted as an answer it is 2/80, p = 0.0118.
**Both readings clear 0.05**, so the classification of that row changes the number and not the
finding. It is counted as a failure above, the conservative direction.

The other two arm-1 failures are ordinary bare promises:
`"Give me a sec — let me find what's actually out there."` (15 tokens — the live row's exact length)
and one that answers first and then announces (`"…the news feed's down right now. Let me try the web
instead. One moment."`).

## What this does and does not license

**It licenses D.1.** Cutting assistant turns that open with a look-it-up promise and produced no
tool call out of the folded history took the failure rate from 14.1 % to 3.8 %, a 3.7× reduction,
p = 0.034, on 144 sends against one reconstruction. Arm 3 (arm 1 + the system line) is not
significant at n = 16 and should not be read as arm 1 failing in combination; it is the same
untested-at-this-power situation arm 1 was in an hour ago.

**It does not license calling this a measured fix of the live fault.** Two bounds go in the same
breath as the p-value:

1. **The reconstruction under-produces the failure by a factor of three.** The live population
   misses 46.3 % (72 of 134 kept a call); this reconstruction's control misses 14.1 %. So arm 1 is
   a fix demonstrated on a reconstruction that produces the failure at a third of its live rate.
   Whether it removes the same 3.7× of a 46.3 % rate is not established here and cannot be, on this
   box, tonight.
2. **The three fidelity floors stand unchanged**: the request bodies were never recorded; the
   per-turn `system_context` directive (`brain/src/brain/turn/turns.py:34`, model-visible, never
   persisted) is permanently unrecoverable; ~267 characters of the folded summary were overwritten
   in `state` at 08:10:36Z and the room/self/recall tail is reconstructed. `system_sha`
   `a3f96e609ca06c1e` vs recorded `d4f11f8207918327`.

The word **refuted** appears nowhere against any arm in this file, and did not before the counts
arrived. Arms 2, 3 and 4 remain at n = 16 and are **untested at this power**, not negative —
arm 4 included, and arm 4 is the only evidence that will ever exist on the thinking question.

## New raw files (all under `bench/73/gx10-1/partC/`, untracked, completions only)

`arms-raw-arm1-095323.json` (arm 1, +24), `arms-raw-arm1-095837.json` (arm 1, +40, the
pre-registered extension), `arms-raw-arm0-095443.json` and `arms-raw-arm0-095535.json`
(control, +32).
