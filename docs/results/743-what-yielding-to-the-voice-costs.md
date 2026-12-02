# 743: what yielding to the voice costs (measurement, read-only)

Brief 743 (planning, 2026-12-02), with planning's addition the same day (section 7). Box: gx10-2. gx10-1 was read only through the read-only URI, `docker inspect`/`logs` and `/metrics`. Nothing was benched, built, loaded or restarted.

**Clocks and window.**
- Clocks read in one call: gx10-1 2026-12-02T20:39:37.942Z, gx10-2 20:39:37Z.
- Window: the last three days, ledger ids 7872293..8326666 (2026-11-29T20:39:37Z..12-02T20:39:37Z).
- Every interval is on gx10-1's clock (gateway rows, `turn_marks`, the brain's `tts_trace`). No gx10-2 stamp is differenced against it.

**Population.**
- Sessions present: `reachy` and `reachy-iv`. There is no bench session, so none was excluded.
- His turns: `source IN ('voice','web')` on `reachy`, 285 + 7 = 292.
- 234 voice turns carry the full chain: a `final` `turn_marks` row joined by `speech_end_key`, an `audio_end` row and a `tts_trace`.

**Provenance.**
- Code: origin/main fe72284d5.
- Queries: `bench/743/QUERIES.sql`.
- Numbers: `bench/743/analyse.py` → `numbers.json`; per-exchange rows in `exchanges.json`.
- Engine reads: `bench/743/engines/`.
- Medians unless a percentile is named.

## 1. The timeline of an exchange (ms from the end of his speech)

**Columns.**
- "Typical" is the median over the 234 turns.
- "Slowest tenth" is the 25 turns whose end-of-speech → first-heard is ≥ 3,700 ms (the p90), with each mark's median taken within that group.
- GPU: A = Tier A on gx10-1; B = Tier B, T = TTS and S = STT, all on gx10-2.

| mark | typical | slowest tenth | GPU, and for how long (median / p90) |
|---|---|---|---|
| his speech starts | −1,719 | −1,585 | S streams the utterance (1.7 s / 4.1 s); its GPU time is **not recorded** |
| first STT partial | −979 | −1,188 | S |
| commit (turn end decided) | +512 | +512 | the fixed 0.5 s silence |
| STT final (second pass) | +560 | +556 | S: Parakeet second pass, 21.8 ms (p90 66.9, n=240) |
| turn admitted | +632 | +681 | |
| `late_context` judgement | +670 → +1,177 | +730 → +1,343 | B, 0.5 s / 1.6 s |
| reply request on Tier A | +701 | +980 | A. Speculation adopted 117 of 234, aborted 44, none 73 (`commit_to_submit`) |
| reply first token | +1,523 | +2,694 | A: TTFT 733 / 1,476 ms; uncached 631 / 1,484 of a 27,976-token prompt |
| first clause to TTS | +1,856 | +3,542 | T |
| audio first heard | +2,681 | +4,541 | |
| reply's last token (A free) | +3,209 | +4,980 | A busy 2.4 s / 6.6 s per reply |
| last clause synthesised (T free) | +7,014 | +10,605 | T busy 4.8 s / 14.4 s per reply |
| audio ends (Pi `played_s`) | +9,019 | +12,732 | audio 6.0 s / 16.1 s |
| afterthought (646) | +7,253 → +8,677 | +11,376 → +14,513 | B, 1.5 s / 2.6 s |
| 725 answer judgement | +8,150 → +8,989 | +10,717 → +13,088 | B, 0.9 s / 1.7 s |
| exchange appraisal | +8,676 → +9,572 | +13,365 → +14,148 | B |

**What the slow tenth spends** (its medians against all):
- TTFT: 1,320 ms against 733.
- Uncached tokens: 994 against 631.
- Commit → Tier A request: 501 ms.
- First token → first clause: 570 ms.
- TTS request → first heard: 738 ms.
- The commit leg does not move.

The 675b chain shows in the rows: the afterthought starts 77 ms after synthesis ends and 2.0 s before the audio ends.

## 2. The room: idle share of each engine within his conversations

**How the room was measured.**
- 77 conversations hold all 292 exchanges. A conversation breaks where the gap from audio end to his next speech exceeds 120 s; 5,447 s of wall time in all.
- Busy time is the union of gateway rows per tier.
- TTS busy time is each `tts_trace` clause's request → end. That covers 974 clauses against 1,045 `tts.accepted` in the service log (`tts-log-window.txt`): 93% coverage.

| phase (wall s, n) | Tier A idle | Tier B idle | TTS idle | gx10-2 GPU (B∪T) idle | STT |
|---|---|---|---|---|---|
| he speaks (498 s, 240) | **65.2%** | **93.2%** | 98.6% | **91.8%** | streaming; not recorded |
| speech end → first audio (773 s, 262) | 19.1% | 81.2% | 71.0% | 52.6% | |
| audio while still synthesising (1,823 s) | 75.5% | 98.4% | 4.5% | 4.3% | |
| audio after synthesis ended (493 s, 262) | 18.1% | **9.7%** | 100% | 9.7% | |
| between turns (1,786 s, 215) | **41.4%** | **82.5%** | 90.6% | 73.9% | |
| two minutes after a talk (9,240 s, 77) | **48.5%** | **91.7%** | 99.8% | 91.7% | |

**Who holds the busy part** (share of the phase's wall time; `occupancy_pct_of_phase`):
- **While he speaks.**
  - Tier A: mull drive 18.4%, prefix warm 12.6%, taste verdicts 4.5%, his previous reply 4.3%.
  - Tier B: about 5% in all.
- **Audio after synthesis ended.**
  - Tier A: warm **88.8%**, mull 20.4%.
  - Tier B: afterthought 66.7%, 725 judgement 44.5%, subconscious 39.1%, appraisal 20.9%.
- **Between turns.**
  - Tier A: warm 38.3%, mull 23.4%, taste 6.4%.
  - Tier B: subconscious 6.8%, appraisal 5.3%.
- **Two minutes after a talk.**
  - Tier A: mull 38.9%, warm 8.9%, look 6.0%, taste 5.5%.

**Reading.**
- gx10-2's room is during his speech and between turns. The gap after synthesis is already filled by the 675b chain.
- Tier A has about 40% room between turns; the rest is the mull and the warm.
- STT is the one engine whose busy time no row records: no per-chunk line, invariant 19 still holds. A per-socket GPU-ms counter on its `/health` would record it.

## 3. What is thrown away (gateway rows with `error` AmbientAborted, CancelledError or GeneratorExit)

**How to read the table.**
- **"s"** is engine time before the cancel.
- **Tokens** are counted only where the row carries a usage block. The Tier A streams do; the Tier B `complete_json` cancels do not, so theirs is "not recorded".
- **"Later ≤15 min"** is a later successful call of the same consumer within 15 minutes. It shows the work went again, not that the input was the same.
- **"Redo cached"** is that later call's median cached fraction.

| tier | faculty (consumer) | n | s | prompt tok before cancel (rows) | output tok lost | later ≤15 min | redo cached |
|---|---|---|---|---|---|---|---|
| A | mull drive (`turn@reachy-iv`), aborted for voice | 59 | 418.6 | 1,568,308 (47) | 3,274 | 59 | 0.90 |
| A | mull drive, cancelled | 17 | 111.3 | 325,033 (9) | 993 | 16 | 0.80 |
| A | taste verdicts (judgements) | 190 | 200.0 | not recorded | not recorded | 181 | 0.0 |
| A | look (`subconscious_look`; 46 at onset per `subconscious.look`) | 43 | 124.2 | not recorded | — | 43 | 0.0 |
| A | page cards (`pages.card`) | 0 | 0 | | | | |
| B | history fold (`history_summary`) | 56 | 52.6 | 68,423 (46) | 2,477 | 56 | 0.0 |
| B | subconscious | 27 | 41.1 | not recorded | | 27 | 0.9 |
| B | goal step + proposal | 9 | 46.1 | not recorded | | 9 | |
| B | `late_context` (yielded to clause 0: 38; re-issued 27) | 42 | 13.3 | not recorded | | | |
| B | appraisal 6, 725 judgement 2, afterthought 3, intent 11, predict 3, reverie 2, unnamed 9 | 36 | 38.6 | not recorded | | | |
| **A** | **background total** | **309** | **854** | ≥ 1.89 M | ≥ 4,267 | | |
| **B** | **total** | **170** | **192** | | | | |
| A | the voice's own: speculation not adopted | 2,557 | 960.9 | 9,008,242 (287) | 1,495 | | 1.0 |
| A | the voice's own: prefix warm aborted at speech onset (+109 cancelled, 11 s) | 784 | 887.4 | 7,094,383 (235) | 757 | 784 | 1.0 |

**Totals.** Over three days the voice threw away about 14 min of background Tier A time, 3 min of Tier B, and 31 min of its own speculation and warm.

**A cancelled mull pass is re-made from scratch, but it is not re-prefilled.** The redo's prompt is 90% cached. What is lost is the decode: 4,267 output tokens, about 167 s at 25.5 tok/s.

**Mull rows.**
- `mind.inner_life.mull` has 464 rows: ran 327, `busy` 69, held by the robot speaking 3, other not run 65.
- **The `busy` refusals are not the voice.** 68 of the 69 have a `reachy-iv` Tier A drive in flight at their stamp (`mull_busy_context`): the mull collides with its own previous pass.

**Afterthought and 725 judgement.**
- 40 offered afterthoughts were withdrawn with reason `his_onset` ("dropped: he spoke first", `afterthought.settled`).
- 5 afterthoughts were `aborted`.
- The 725 judgement had 2 `failed` "held:".

**Not recorded, and the row that would record it:**
- **A mull pass or look deferred before it starts** (INFO only): `mind.inner_life.held` (738).
- **A subconscious pause:** `subconscious.paused` (738).
- **A taste scan stopped by `AmbientHeld`:** a `taste.held` counter.
- **Prefill done at a Tier B cancel:** a `prefilled_tokens` field on the gateway row.

## 4. The prefix

**Tier A's live cache** (`/metrics` `cache_config_info`):
- Prefix caching is on: 683 blocks, **1,034,938 tokens**, `mamba_cache_mode=align`.
- `num_preemptions_total` is 0 since the 12-02 boot. The hit rate since that boot is 117.2 M / 126.9 M = 92.3%.

**The mull's prompt.**
- A median 41,795 tokens (2,645 calls; 115.5 M in three days, which agrees with 737's 38.4 M a day).
- That is 4% of the pool, and it is itself 90% cached.

**Does a background call displace the reply's cached prefix? No, on these rows.** The table reads the reply's first request (`turn@reachy` burst 1, no error):

| reply's first request | n | uncached median / p90 | cached frac | TTFT median / p90 | uncached > 5,000 |
|---|---|---|---|---|---|
| a background Tier A call (mull, cards, verdicts, look) ended < 60 s before | 185 | 640 / 1,272 | 1.00 | 734 / 1,392 ms | 0 |
| a mull call specifically, < 60 s before | 101 | 654 / 1,391 | 1.00 | 734 / 1,483 ms | 0 |
| none in the 60 s before | 84 | 612 / 1,322 | 1.00 | 690 / 1,497 ms | 0 |

**Reading.**
- The medians differ by 28 tokens and 44 ms, and the p90 runs the other way.
- With a 1.03 M-token pool and about 70 K tokens of live prefixes (reply plus mull), LRU eviction never reaches the reply's blocks.
- The mull's cost is compute, not cache. Its uncached tokens are Tier A's largest prefill load, 14.3 M in three days: warm 13.1 M, speculation 9.0 M, taste 4.8 M, page cards 2.6 M, his replies 1.14 M. At results 69's 0.4715 ms a token that is about 6,700 s of prefill.

## 5. What each engine can do today (live flags and docs; nothing tried)

| | request priority | preemption between tokens | pause / resume | prefix pin or keep per class |
|---|---|---|---|---|
| **Tier A**: vLLM 0.1.dev20073+g8e685d198, `qwen38-flash`, port 18300 (live argv) | yes: `--scheduling-policy priority` orders the waiting queue; the brain sends 0 for voice, 1/2 for ambient | no. Preemption only on KV shortage (0 since boot); a running prefill is not stopped for a priority-0 arrival (results 49 D; 53 F.3: 1,767 ms median against 511.5 clear) | no: abort by disconnect. A re-sent prompt re-hits its cached blocks (redo 0.90, §3), so resuming the prompt is free; generated tokens are not kept | no flag. Global LRU prefix cache, no per-request pin or cache salt in the argv |
| **Tier B**: same vLLM build, `tier-b`, :8004 (`docker inspect`) | yes, `--scheduling-policy priority` | no (`num_preemptions_total` 0) | no: abort by disconnect; mid-prefill floor 153.5 ms (599) | no: LRU prefix cache, block 1,072, 959,208 tokens |
| **TTS**: faster-qwen3-tts 0.2.6 `run_server.py`, :8013 | no: one `_model_lock`, first come first served | no, but a hang-up is heard at the lock (20 ms slices) or between chunks (490 (2)) | no | no (voice reference only) |
| **STT**: nemo-speech 0.1.0 streaming, batching off, :18801; Parakeet second pass, :18804 | no | no | no | n/a. `/health` only; no per-request record |

Decision 299 stands as read. The live engines have priority, but none of them can pause, preempt compute or pin a prefix.

## 6. Levers (at most six; none built)

1. **Think on gx10-2 while he speaks and between turns.**
   - Room: Tier B is 93.2% idle across 498 s of his speech and 82.5% across 1,786 s between turns. That is about 1,950 s of room inside conversations in three days.
   - Cost: STT shares that GPU, and its load is not recorded. A pass must abort at his speech end, not at commit, or the 153.5 ms floor (599) lands before `late_context`.
   - Needs: the STT counter first.
2. **Keep a cancelled mull's output, not only its prompt.**
   - The redo's prompt is already 90% cached, so this buys only the lost decode: 4,267 tokens, about 167 s in three days.
   - Cost: a `continue_final_message` re-entry for the pass.
   - Small: starting from scratch is already nearly free.
3. **Cut the mull's uncached prompt.**
   - About 5.4 K uncached tokens a call (14.3 M / 2,645), about 6,700 s of Tier A prefill in three days, the largest load.
   - Putting the volatile lines behind a stable head shortens each pass on Tier A, and so its chance of meeting his turn.
   - Cost: prompt reordering. The reply's prefix is not at stake (§4).
4. **The prefix warm inside a conversation.**
   - It holds 88.8% of Tier A while audio plays after synthesis and 38.3% between turns.
   - 784 warms were aborted at his onset: 887 s and 7.1 M prompt tokens.
   - The reply's uncached tokens stay at about 630 either way. Whether the reply needs the in-conversation warm is **not answerable from rows**; an A/B on its period would answer it.
5. **Taste verdicts off Tier A, or batched.**
   - 6,333 completed Tier A calls in three days, 4.8 M uncached tokens, 190 cancelled (200 s).
   - It is on Tier A by task 314's accuracy reading, so that accuracy is the cost.
6. **An engine-side pause or priority preemption: none to take.**
   - Priority is on, and preemption never fires (0) because the KV cache is never short.
   - It would mean a vLLM change, or Infernix gaining priority (decision 299). No row shows a case where it would buy more than the 153.5 ms abort floor.

## 7. Does the after-exchange judgement finish before he speaks again? (planning's addition)

HIS WORDS (2026-12-02): "Let's measure the unknown and then draft the design".

**Population and marks.**
- 200 exchanges whose next turn of his lands within five minutes of the commit; 172 of them have the next onset recorded.
- **Started** and **ended** come from the Tier B gateway row: priority 1 for 725's `curiosity_answer` (matched to `curiosity.answered`, pass `exchange`), and `for_run` for the afterthought.
- **Submitted** (when `exchange_chain` queued it) is **not recorded**. A `submitted_at` on `curiosity.answered` and `afterthought` would record it.

| | 725 judgement | afterthought |
|---|---|---|
| with a call / exchanges | 186 / 200 (12 no row, 2 failed "held") | 186 / 200 |
| start − synthesis end | +184 ms | +77 ms |
| start − audio end | −1,744 ms | −2,020 ms |
| end − audio end | −684 ms | −177 ms |
| end − his next onset | −3,330 ms | −3,088 ms |
| **ended before his next onset** | **93.1%** (of 160) | **96.3%** (of 162) |
| ended before his next commit | 95.7% | 100% |
| cancelled in the window | 2 AmbientAborted, both re-asked | 3 cancelled; 40 offers withdrawn at his onset |

**Ended before his next onset, by cohort:**

| cohort | n | 725 judgement | afterthought |
|---|---|---|---|
| back under 3 s (audio end → onset) | 90 | 88.9% | 92.6% |
| back 3–10 s | 54 | 95.0% | 100% |
| back over 10 s | 56 | 100% | 100% |
| liveliness low (< 0.4, `social.engagement.level`) | 68 | 96.2% | 100% |
| liveliness mid (0.4–0.7) | 48 | 88.6% | 94.9% |
| liveliness high (≥ 0.7) | 84 | 93.8% | 94.3% |

**Sizes.**
- 725 judgement: prompt 777, output 19 (p90 55), 0.9 s (p90 1.7).
- Afterthought: prompt 601, output 40 (p90 86), 1.4 s (p90 2.5).
- Run clear (no other Tier B call or TTS clause overlapping): judgement 0.7 s (n=11), afterthought 0.8 s (n=7).

**(a) Free gx10-2 GPU between synthesis end and his next onset** (167 exchanges; window minus Tier B ∪ TTS busy):
- Median: a 4.8 s window with **2.0 s free**.
- Fastest quarter of his returns (43 exchanges, window ≤ 3.4 s): a 2.9 s window with **0.4 s free**.

**(b) A further 60 output tokens.**
- The `complete_json` rows report TTFT equal to the total, so the rate is a fit over the 3,339 Tier B calls with no Tier B or TTS overlap: 0.146 s + 0.018 s per 1 K prompt + **0.0165 s per output token (60.6 tok/s)**.
- **60 more tokens add about 0.99 s.**
- That fits the median's 2.0 s free.
- It does not fit the fastest quarter's 0.4 s, where the under-3 s cohort (89%) is already the weakest cell.

Raw: `bench/743/` (`gateway.tsv` every gateway row, `exchanges.json`, `numbers.json`, `hist.tsv`, `tts-log-window.txt`, `engines/`). The 18 MB ledger dump is not committed; `QUERIES.sql` re-takes it.
