# Turn-latency invariants: what has broken, how it showed, how to check

Started 2026-09-23 04:00Z on Ryan's words: "let's make sure to document these in a
place where future investigations into turn performance will find them
if regression occurs or we face similar issues in the future." Read this
before any investigation of the robot's turn latency or the engine's
memory, and before any model or engine migration (Ryan, the same day:
"In some months a Qwen4.0-Next-Flash model is scheduled to come out and
we will likely try to migrate to it"). Every entry names the symptom as
it appears in the ledger or the engine's log, the check that finds it,
the results file that established it, and the fix taken. Numbers are the
results files'; this file quotes, it does not measure. Add an entry
whenever a task finds a new one, in the same push as its results file;
correct an entry with a dated line rather than rewriting it.

## The chain, and the baseline to compare against

A voice turn is: end of speech → STT final → the brain's first request
(the first clause, `first_clause_hold`, aborted at a clause boundary) →
the continuation request → clauses to TTS → first audio heard. The
ledger legs and their joins are in results 55 D7
(`bench/55/gx10-1/D7-turn-legs-old-vs-arm2.txt`) and results 69 B.1.
Baselines on the engine kept on 2026-09-23 (results 69): prefill
TTFT = 237.9 ms + 0.4715 ms per uncached token (2,121 tok/s); decode
25.5 tok/s; Ryan's first request carries a median 488 uncached tokens
(task 70 A.1). The old vendor engine's per-leg medians are results 56
column A and results 55 D7 (eos→first heard 2.71 s).

**2026-11-28 (680): THE CHAIN ABOVE HAS NO CONTINUATION REQUEST ANY MORE.**
Request 1 is no longer aborted at the first clause: it reads on to the end
of the reply (`BRAIN_FIRST_CLAUSE_ONE_REQUEST`, on), and the voice cuts every
clause from that one stream. 679's request-2 lead (cut to its first delta,
median 731 ms on 18 traces) is gone from the hand-over. The `decode_pacing`
row reads `requests` 1, `one_request` true, `hold_release` `one_request`,
`continuation_*` null, and `first_clause_cut_ms` for the cut. Its token
counts are now REAL, because the usage block arrives: a figure from before
this stamp priced request 2 only. A fold (645) and a tool lap still take a
second request. `BRAIN_FIRST_CLAUSE_ONE_REQUEST=0` restores the two requests.

**RE-DATED 2026-10-16T02:35:03Z (results 194 stage 2, gx10-1): EVERY TIER A
LATENCY FIGURE IN THIS FILE TAKEN BEFORE THAT STAMP STANDS ON A DIFFERENT
PAGE-CACHE STATE, and a comparison across it is not a comparison.** The b12x
image pull -- 16.94 GiB on disk, taken beside the serving engine with `mincore`
before and after over the same 41 named files task 112 used -- took the live
engine's resident set from **21.42 to 9.29 GiB** (5,614,122 -> 2,435,261 pages)
and the 26.82 GiB PLE packed table, which this engine reads on the DECODE path
under `VLLM_PLE_CPU_OFFLOAD=1`, from **265,337 to 5,310 pages: 98.0%**, with no
self-re-warm (+104 pages in 4.5 min). The engine answered 200 throughout, in
about 1 ms, which is the reading that explains itself: the table was **already
96.2% cold at baseline**, so there was little left to lose on the decode path
and a served 200 says nothing about what a warm table was worth. Two
consequences for any investigation that starts here. (1) A decode-rate or TTFT
figure dated before the stamp and one dated after are separated by a page-cache
eviction nobody will remember, so the stamp is named in the comparison or the
comparison is dropped. (2) The premise under the n-gram clause in `CLAUDE.md`
was wrong in both halves for the engine serving since 2026-10-02 -- it DOES
mmap a table and held 5,345,630 of 25,839,731 shard pages at baseline, not 884
-- and that note carries its own re-dating. **The standing clause is
unchanged**: at each engine swap the resident set is read with `mincore` and
both notes re-dated, and a write's outage is decided by that reading rather
than by the rule's old figure.

**2026-10-30 (335, gx10-1): A QUESTION NOTHING CONSUMES IS OFF THE CHAIN.**
The `addressed` shadow ask was an `await` inside the turn gate, ahead of the
addressing ruling and of `_apply`, on every voice turn -- p50 **85 ms**, p90
112 ms, max 456 ms over 1,276 asks, 5.75 asks per turn (results 334) --
while nothing consumed its answer (RYAN-DECISIONS 61), so it was additive on
the eos-to-first-heard leg of every turn of his. The ruling and `_apply` now
run first and the ask is a background task
(`GateStack._start_addressed_shadow`) that writes the same `social.decision`
row late from the ruling it was handed; the four counters are on
`/health.social.addressed_shadow`. Any per-leg figure in this file taken
before this stamp on a turn that was asked carries those milliseconds, and
the knob (`BRAIN_DECIDE_ADDRESSED`) is unchanged -- whichever way decision
129 goes, this leg is already off the path.

**2026-11-15 (490 (2), gx10-2): A BARGED CLAUSE KEPT THE TTS ENGINE.** The
brain's `tts_cancel` closes its HTTP response to `tts-qwen3-vc`; the service's
producer thread (`deploy/tts-qwen3-vc/run_server.py`) never heard it and held
`_model_lock` until the cancelled clause was synthesised to its end, so every
request behind it -- the next barged clause, then the reply -- queued. Symptom:
a reply's TTS first byte in seconds right after a run of barges, Tier A idle
(476's hour: 3097 ms, 1.3 s after the third cancel in 12 s); the service log's
`tts.lock_acquired ... since_accept_ms=` in the thousands. Bench (brain's own
`Qwen3TtsEngine`, 222-char clauses cancelled 250 ms after first byte): cold
558-577 ms, the start after three cancels 8188 and 8267 ms, its lock wait
7588 and 7628 ms. Fix: a stop set when the response stream is closed or
cancelled, the hang-up heard on `receive` at once, the lock taken in 20 ms
slices and given up, the generation closed between chunks. Service code: live
only at that unit's next start from the updated tree.

**2026-11-27 (667, gx10-1): RECALL'S 0.4 s WAS A BUDGET, NOT A BOUND.** The
legs checked it between reads on a worker thread and the turn awaited the
thread with no bound, so one read in flight held the request: 12 of his
voice turns in 14 days left 4.4-19.1 s after the commit, the `recall` row
reading `deadline_s 0.4` beside `query_ms` 4,271-19,002. The read was
`HistorySource.heard_during` (under `_hydrate_turns`, whenever a recalled
line was `overheard`): `ts >= since` beside the event took
`ledger_source_ts` and ran `json_extract` on every gateway row since the
oldest overheard line, 1.5-2.5 s warm for an October line on 4.3M gateway
rows. Symptom: a `recall` row's `query_ms` over its `deadline_s` (before
667), or a `commit_to_submit` row's `ms` over the deadline (after). Fix: the engine's
wait leaves at the deadline (`RunEngine._prepare_recall`) and the late result
is held; the read is an id floor on `ledger_source_event_id`, and
`cut_points` (the same shape, on the history's build) takes the same floor.
The row's `legs` (recall, invited reads, the kept results' embed, the first
`assembler.build`) name which leg a slow turn spent.

**2026-12-11 (959, gx10-2): A STANDING SENTENCE GOES IN THE SEAL, A LINE'S
MARK IS FIXED WHEN IT IS WRITTEN.** 959 tells the reply a typed line from a
heard one. Its sentence (`mind.common.TYPED_LINE`) is in the prelude's head
beside `MISHEARD_WORD_LINE`, so it is sealed at boot and 04:00 and never
rendered per turn; its `(typed)` mark is on his typed lines, read from
`turns.source` as the line is made (`history._entry`, `tail_lines`,
`assembly.his_words_line`), so a line already in the region never changes
bytes when a later turn arrives. The cost is a ONE-TIME move at the restart
that lands it: the prelude grows by one sentence and each typed line of his
already in the region re-renders once (an untagged typed line is now headed
with his name); after that the warm's `cached_tokens` must read as before.
Any per-turn rule of this kind takes the same two shapes: a sentence in the
seal, a mark from a column that never changes.

## Invariants

1. **The brain's block pin equals the engine's attention block.**
   `BRAIN_PREFIX_BLOCK` must be the number the engine prints at start
   (`interface.py:915 Setting attention block size to N tokens`), which
   changes with `--kv-cache-dtype` (fp8 makes it larger) and with MTP
   (the drafter enlarges it); `/metrics` reports 4 and is not the
   source. Symptom: the warm's `uncached` fixed at a large constant on
   an identical prompt (3,634.9 ms ± 128 on block 3,184 under a pin of
   800, results 55 D.5); `cached_tokens` values that are not multiples
   of the engine's block. Check: the distinct `cached_tokens` values
   over a day are all multiples of one number, and that number is the
   engine's line. Fix: the pin follows the printed block at every
   engine boot (task 55 Part D). **2026-09-25: the pin is now REQUIRED
   and is the only source.** `align.resolve_block_size` took four --
   the pin, then `/metrics` (which its own comment called "the
   authority"), then the Tier A unit log, then a compiled-in
   `DEFAULT_BLOCK_TOKENS = 1568` -- so an unpinned brain aligned to
   `block_size="4"` off `/metrics`, or to a dead engine's 1,568,
   **silently**. It now raises `BlockSizeUnset` and the brain refuses
   to start, naming `BRAIN_PREFIX_BLOCK` and the number to set; the
   1,568 default is deleted and neither probe is consulted.
   `deploy/brain.env.example` carries `BRAIN_PREFIX_BLOCK=1600`
   uncommented, because that file is the fresh-box template and a
   required setting missing from the template is a box that will not
   boot. The two instruments that establish 1,600 on this engine are
   its own serve line and the cache's hit granularity (n = 2,201
   non-zero `cached_tokens` since that line, GCD exactly 1,600, zero
   violations of `% 1600`) -- **not** `/metrics`. Open: a startup
   comparison of the pin against the engine's line with a warning
   (item 34) -- still open, and now the only guess left in the path:
   refusing without a pin does not check that the pin is *right*.
2. **With MTP on, vLLM withholds the last complete cached block.**
   `drop_eagle_block` in `v1/core/single_type_kv_cache_manager.py` and
   the scheduler's `last_cache_position` back-off, both conditional on
   a speculative config (results 55 Part E; results 58 boot 1 on the
   MiaAI runtime). Symptom: the warm's `cached` settles exactly one
   block below its prompt's floor; `uncached` = block + partial. Fix
   taken: MTP off. MTP with the block kept needs a cache-manager patch
   and is open.
3. **The seal lands on the engine's block boundary.** The history
   region's first seal can race the tools realign at boot and record a
   size measured against an 8-tool prefix under a 9-tool count, 164
   tokens off (task 70 A.3; `assembly.py:574`, `history.py:1592`,
   `app.py:1462-1463`; the 164 confirmed by the engine's `/tokenize`).
   Symptom: one warm family N+17 / M / (N−M+17) with M a multiple of
   the block and N−M not (17453 / 16000 / 1453, n 295, 1,029.6 ms)
   beside families N+17 / N / 17 at 220 to 460 ms; the brain's
   `prefix_tokens` (its belief, `assembly.py:706-711`) disagreeing with
   the engine's `prompt_tokens`. Check: any warm `uncached` above 17
   persisting past one row. Fix (task 70): tools registered before the
   first align, every region re-sealed after any realign, a
   recorded-size against fresh-count check that refuses on mismatch.
   *2026-09-23, taken and measured (line numbers are HEAD, after the fix;
   the fault's own lines are `e0be9bbd^`).* The fix: the gate stack and the
   `rest` family moved above `_render_prelude()` (`app.py:1515`) — in HEAD the
   moved block is `app.py:1478-1492` and `:1504-1512`; `realign_and_rewarm`
   (`app.py:2939`) now re-seals every region; and `assembly.py:611-618`
   re-counts the base with the seal's own counter and raises
   `StaleAlignmentError` (`align.py:467-486`; `:502-521` after the
   2026-09-25 log-line patch of invariant 14) rather than sealing against the
   stale size at `assembly.py:620`. The fault itself: `history.py:1618`
   subtracts two counts of two different prompts and `history.py:1643` keeps
   the bytes. Published e0be9bbd, `brain_started` **2026-09-23T04:15:59.742Z**.
   Boot log: `prefix aligned 13019 -> 16000 (9 tool(s) counted)`, **no
   `scheduling a realign` line**, `re-sealed (first) ... prefix 16000 ->
   17600`. On the wire **17453 / 16000 / 1453, n 309, mean 1,030.3 ms became
   17617 / 17600 / 17 at 237.4 ms**, three consecutive settle rows; and the
   re-seal read landed on Ryan's own turn at **04:22:25.924Z, 19217 / 19200 /
   17, 307.3 ms**. The 164 is `rest`'s spec block, confirmed against the
   engine's `/tokenize` (10,796 bare, 12,728 with 8 specs, 12,892 with 9) and
   stable across list length and system text. Caution on reading the healthy
   families: their MEANS are dragged by rare multi-second maxima (the engine
   serving something else), so `19217/19200/17` means 615.1 ms; the figure
   stable across every healthy family is the **minimum, 179.9 to 230.1 ms**.
   A twelfth group, `21617 / NULL / 21617` n 67, is aborted warms
   (`AmbientAborted`) where cached NULL is unknown, not zero.
   `Brain.start()` is driven by no test, so the publish was the reorder's
   first exercise.
   *2026-11-07 (brief 383, gx10-2's read of gx10-1 on 92fa5f78): THE SAME
   SEAL, BROKEN FROM THE OTHER SIDE -- A REGISTRATION DURING THE REALIGN.*
   `_on_tools_changed` returned early whenever `_realign_task` was not done,
   on the comment "it re-reads the registry when it runs"; but
   `realign_and_rewarm` read the specs at its START, so a family registering
   while it aligned, re-sealed or re-warmed was never counted. At 04:18:49
   home_assistant scheduled the realign (`prefix REaligned 15964 -> 17600 ...
   15 tool(s) counted`) and roon's 8 tools landed during its re-warm: turns
   sent 23 tools (`turn_request.tool_count`) against a 15-tool prefix, every
   per-turn reseal after it was refused (`aligned prefix counts 19113 tokens
   now and was sealed at 17600`, `assembly.py` `seal_history`), and
   `/health.history_reseed.ok` read false -- the 03:44 boot did the same.
   Symptom: `prefix_tools` on `/health` below the ledger's `tool_count`; a
   "reseal failed" WARNING per turn. Fix (383): the task re-reads the registry
   after its re-warm and runs another align + reseal + re-warm pass on a
   difference (cap `REALIGN_MAX_PASSES` 3, then `realign.unsettled`), the
   realign's reseal writes `/health.history_reseed` (`via: realign`), and
   `/health` carries `turn_tools` and `prefix_tools_differ`. Check: those two
   fields equal and false, and no "reseal failed" line after the boot's last
   `tools: family ... changed the rendered specs` line.
   *2026-11-08 (brief 404, gx10-2's read of gx10-1 on 474d8d1f): THE PER-TURN
   RESEAL STILL RAN WHILE A REALIGN WAS OWED.* At 05:32:48Z, 7 s after the
   restart, reachy-iv's reseal counted 23 tools against a base the pending
   realign had sealed with 15 ("the aligned prefix counts 17069 tokens now and
   was sealed at 15744") and was refused; the realign re-sealed it 2 s later.
   Harmless, but a WARNING and a swallow row per boot. Fix (404):
   `reseal_history` defers to an owed realign (`deferred_to_realign`, no
   error), and ONE asyncio lock, `Brain._prefix_lock`, covers every change to
   the base and every seal measured from it -- the realign's align + reseal,
   the 04:00 rebuild, the per-turn `seal_history`, and the On-my-mind prelude
   re-seal (`reseal_prelude`, which measures the new prelude off the loop
   with `aligned_tool_specs` and installs prelude and both seals in one
   synchronous step). The lock is never held across a warm. Check: no
   "reseal failed" line in a boot's first minute.
   *2026-11-08 (brief 407, gx10-2's read of gx10-1 on 0dd8edab): EVERY BOOT
   SEALED THREE TIMES.* The integrations were built BELOW `_align()` and probed
   2 s into the scheduler's loop, so home_assistant (4 tools) and roon (8)
   registered after the boot seal on every boot: 05:32:43 `prefix aligned`
   with 11 tools (15104), `REaligned` with 15 (15744) at 05:32:46 and with 23
   (17056) at 05:32:50; 06:35:10 11 -> 15 -> 23 (17280); 07:37:53 10 -> 14 ->
   22 (17184). Each realign is a full re-prefill of the warm, and the cold
   first pass of a 17k prefix twice over, at boot. The 22 is the briefing
   family, absent and correctly so: at 07:20:05 `briefing_summarize` was held
   by the gateway and wrote `state.briefing.summary` as `no_news`, `reason:
   held` (read with `?mode=ro`), so `apply_family` withdrew it and the 07:37
   boot found no fresh row. Symptom: more than one `prefix (aligned|REaligned)`
   line in a boot's first ten seconds, the later ones after a `tools: family
   ... changed the rendered specs` line. Fix (407): `start()` builds the
   integrations above the seal and `IntegrationSupervisor.probe_at_boot` runs
   one probe per FAMILY-OWNING integration, bounded by
   `BRAIN_INTEGRATION_BOOT_PROBE_S` (2 s, the first probe's own wait); a probe
   still out at the bound is cancelled and probed on the scheduler as before;
   an answered one is armed from its own backoff, not asked again at +2 s; the
   briefing (no family, keyed on its row) is not probed. Check: one `prefix
   aligned` line per boot, after `integrations: boot probes done in N ms`, and
   `tools: the boot seal counts N tool(s)`; `/health.boot_seal.tools` equal to
   `turn_tools` and `late_families` empty unless a family truly arrived late
   (a probe past the bound, a probe that failed and recovered, or the briefing
   at its next summary).
4. **Under mamba `align`, a prefix caches one prefill chunk per pass.**
   A prefix longer than `--max-num-batched-tokens` needs several warms
   to cache in full (16,023 tokens: 11,200 → 15,200 → 16,000; results
   55 read 3, results 56 seal passes). Symptom: the first warm after a
   re-seal caches to the first chunk boundary and the next turn pays
   the rest. Fix taken: the warm repeats until `cached_tokens` stops
   growing, cap 3 (task 57 B). The vendor build sealed in one pass.
5. **Every flag of the previous engine's live argv is a named
   deviation on the next.** `--scheduling-policy priority` was dropped
   for seven boots (results 55 read 3): the brain's priority 0 for
   voice and 1 for ambient work is ignored under FCFS and a turn queues
   behind describes. Check: the live container's argv against the last
   engine's identity file, flag for flag (the CLAUDE.md rule).
6. **The multimodal processor cache leaks host memory per image.**
   EngineCore's mirrored cache keeps zero-copy views into ZeroMQ receive
   frames (`v1/serial_utils.py`, `v1/engine/core.py:977-979`,
   `multimodal/cache.py:712`), 24,484 kB per SEV clip describe, and
   never hits because camera frames never repeat. Symptom:
   `VLLM::EngineCore` RssAnon rising in page-aligned steps with
   describes and flat without; the memory watchdog stopping the engine
   at its free-memory floor with `MemAvailable` still about 10 GiB
   (results 61, 66, 68). Fix taken: `--mm-processor-cache-gb 0`
   (results 68: 65 describes → +8 kB against 13 → +251 MiB). An upstream
   vLLM defect, to be reported.
7. **The thinking-budget field costs prefill on some runtimes.**
   `thinking_token_budget` sent with thinking off cost 0.2 to 0.35 s a
   request on the recipe stack (results 55 read 3); not sent when
   thinking is off since task 57 A. Check on any new engine: the
   turn-shape bench with and without the field at identical uncached.
8. **The first-clause floor is a character count, not seconds.**
   `BRAIN_FIRST_CLAUSE_MIN_S` converts once into spoken characters
   through three constants fitted on clause-0 rows (`pacing.py:591`;
   the constants at :379, :394, :401), binds only on sentence marks,
   and also ends request 1 (results 69 Part A). A refit's population is
   `reason='audio_end'` only; fitting cancelled or barged clauses
   triples the lower tail and inflates the floor (task 70 B.1: 37 → 72
   wrongly, 37 → 34 correctly). The refit script has no `reason` filter
   (open defect). The constants are refitted whenever the model or the
   TTS changes (the code's own rule at `pacing.py:297-406`).
   *2026-09-23, the refit on the original population* (`reason='audio_end'`,
   n 853 against the 2026-09-11 fit's 833): **a 973.41, b 62.813, p5
   −1,052.1, sd 654.7**, against the live 697.80 / 60.146 / −913.9 / 840.0.
   2.0 s converts to 34 spoken characters, so the refit barely moves the
   conversion and the scatter IMPROVES. The contaminated fit (all reasons)
   gave 921.19 / 53.533 / −2,727.7 and 72 characters, and could not reach a
   24-character floor from any seconds value at all — a conversion that
   cannot reach the target from any input is not describing the voice.
   `bench/70/gx10-1/refit_by_cause.py` reproduces both and prints the
   population split first. **The population grows while the robot talks** —
   `audio_end` read 853 at 03:35Z and 855 by 04:22Z, moving a 973.41 → 971.44
   — so constants written into `pacing.py` cite the run they came from; these
   are the 2026-09-23T03:35Z run. The conversions are stable across the drift
   (2.0 s → 34, 24 chars → 1.37 s). And the by-value filter is not merely
   cruder but WRONG: of the 104 rows at exactly 640.0 ms, seven are
   `audio_end` — real syntheses the value filter deletes — while partial
   syntheses at any other duration stay in.
8b. **The per-clause gap IS the TTS engine's time to first byte, because
   the clause pipeline is serial.** `_run_queue` awaits each clause's whole
   `_speak` — engine stream exhausted and every frame handed to the socket —
   before pulling the next (`gateway_voice/session.py:2269-2286`, the gate at
   `:2282-2283`), so clause N+1's synthesis cannot start until N is fully
   written. Measured over 588 boundaries on five nights: the request goes out
   a median **0.1 ms** after the previous clause's last byte and the engine's
   first byte arrives **574.5 ms** later; observed gap 575.3 ms. Gap ≡ TTFB,
   the brain adds 0.1 ms, and **95.1% of boundaries already had the next
   clause's text queued** (`put_nowait` into an unbounded queue,
   `session.py:1698`, the queue itself at `:479`) — only the synthesis is
   missing. Across five nights that is **338.0 s of 2,720.1 s of reply production, 12.4% of all
   speaking wall time** (task 70, results 70).
   **FOR ONE DAY THE GAP WAS READ OFF THE SENT PAIR. IT IS `t_end_ms` AGAIN.**
   This block used to read "From task 71, READ THE GAP OFF THE SENT PAIR, NOT
   `t_end_ms`", and that was a rule about live rows. Task 71 ran the producer
   a clause ahead of the sender, which made `t_end_ms` and `t_first_chunk_ms`
   PRODUCTION stamps while the wire was elsewhere, so a boundary read off them
   reported the overlap as if it were the gap; `ClauseMark` grew
   `t_first_sent_ms` and `t_last_sent_ms`, set by the sender, and over that
   window the per-boundary gap is clause N's `t_last_sent_ms` to N+1's
   `t_first_sent_ms`. **Task 84 removed the lookahead on 2026-09-24 and those
   two fields went with it**, so:
   — rows written **before 2026-09-24** carry `t_first_sent_ms` and
     `t_last_sent_ms` on every clause entry, `None` on every clause the serial
     path made — which is every clause after 2026-09-23 08:18:56.056Z, when
     the knob went to 0 (results 71's own table of that day, `:57`);
   — rows written **on or after 2026-09-24** do not carry the keys at all, and
     the boundary is read as it always was: clause N's `t_end_ms` to clause
     N+1's `t_request_ms`, which on a serial pipeline are 0.0–0.4 ms apart.
   A window that spans the date must be read by **which keys the row has**,
   never by assuming either shape; `.get(...)` on a row that predates the
   change and on one that follows it answer `None` for two different reasons.
   **The same removal takes a third key off the clause entry: `take`**, task
   71's instrument for which of the producer's two lines it waited at
   (`waited_on`, `wait_room_ms`, `wait_text_ms`, `room_blocked`, `text_empty`,
   `ahead`, `lookahead`, `held_bytes`, `budget_bytes`, `room_set`). It
   described a gate that no longer exists and it was `null` on every row the
   serial path wrote, i.e. on every row since 08:18:56.056Z that day. The
   reply-level total `t_last_sent_ms` in `totals()` is a DIFFERENT field, is
   not task 71's, and is untouched — it predates the lookahead and
   `tests/rules/test_tts_trace.py` asserts it.
   A row that changes meaning under an unchanged name is the fault this file
   exists to stop, and a key that disappears with the feature that wrote it is
   the honest form of the same change — this paragraph is its record.
   **AND THE GAP IS NO LONGER THE FAULT.** Read against live stamps over 491
   boundary pairs the service's first byte has never run the Pi's buffer dry;
   the audible gaps are TEXT STALLS. The margin model, the two populations and
   the rule for reading them are the dated task-71 block at the END of this
   entry, and it supersedes any reading of 574.5 ms as "the gap Ryan hears".

**From task 72, THE TTFB IS THE TTS SERVICE'S FIRST CHUNK, AND IT IS 78 %
CODEC DECODE.** The service synthesises one request at a time:
`openai_server.py:76` defines `_model_lock = threading.Lock()  # prevent
concurrent GPU inference` and the PCM streaming path holds it across the entire
generation loop (`:373`, inside the producer thread started at `:407`). A clause
sent early gets its headers at once and its audio one first-chunk latency after
the previous clause's producer releases the lock — which is why lookahead on the
brain side changed nothing, and, once results 78 Part C showed the lock is
structural rather than conservative, why task 84 removed the lookahead outright
on 2026-09-24 (see the end of invariant 8b).

The first chunk costs **prefill + `chunk_size` codec steps + that chunk's
decode**. Measured on gx10-2, warm, one request in flight, `chunk_size` 8: setup
before generation 91.5 ms (16 %), prefill 28.7 ms (5 %), chunk-0 decode 436.9 ms
(**78 %**), first chunk at 557.1 ms, client first byte 563.0 ms — against
gx10-1's 559.3-595.2 ms from the other end. **The lock costs 0.05 ms with one
request in flight**, so `chunk_size` is the lever on this number and the lock is
a question about CONCURRENCY only.

`chunk_size` lives per voice in `deploy/tts-qwen3-vc/voices.json`, read at
`openai_server.py:382` with a default of 12, hot-reloaded on mtime by
`resolve_voice()` (`:258-273`) **per request** — so a change takes effect on the
next request and the `Hot-reloaded` line appears ON that request, never before
it. It is **8** in service: 8 steps, 640 ms of audio per chunk at 24 kHz.

THE CHECKS. The service's own timing lines (task 72 A.1, from
`deploy/tts-qwen3-vc/run_server.py`, which rebinds
`openai_server._stream_chunks`): `tts.accepted`, `tts.lock_acquired` with
`lock_wait_ms`, one `tts.chunk` per chunk carrying `prefill_ms`, `decode_ms`,
`pcm_bytes`, `audio_ms`, and `tts.finished`. Without them the service records no
time at all — uvicorn's default access line has no time field, and the engine's
own per-chunk timing dict was being discarded at `openai_server.py:379`. Two
source ports alternating in that access log is the second check: the client is
not serialising, the service is.

THE TRAP IN THE NUMBERS. **The TTS stream is 24 kHz** (`openai_server.py:74`,
`SAMPLE_RATE = 24000`), while the body's sample-clock sink is 16 kHz after the
resampler. Dividing TTS bytes at 16 kHz inflates every duration by 1.5x and makes
640 ms chunks read as 960 ms and 12.5 steps/s read as 8.33 — an error this
project made and caught only by logging `pcm_bytes` instead of inferring audio
from a step rate. Count the bytes; do not infer the audio.

**From task 78, `context_frames` IS A NULL AND THE "SETUP" WAS NEVER SETUP.**
Two things results 72 left open are now closed, both negative.

The ~106 ms of "setup before generation" (results 72 B.1) is **not** the seed,
the text split or the voice-clone prompt load: those total **1.1 ms**, the prompt
load being 0.619 ms because the wrapper precomputes the embedding to a `.pt` at
startup. It is the **chunk-0 waveform decode**, 88.8 ms, plus 2-4 ms of prompt
construction, with ~19 ms unattributed — the same consumer-side decode this
section describes above. That B.1 measured it FLAT across every `chunk_size` was
the clue: a per-chunk cost on a chunk that exists at every size looks exactly
like that. There is nothing to cache.

And `context_frames` (`model.py:953`) does **not** move the cumulative buffer
minimum. At `chunk_size` 4 the values 25, 12 and 6 all read ≈ **+33 ms**, twice
each. An earlier arm reading 12/12 draining at 25 was one anomalous first arm on
a freshly started container; pacing and the second container were both eliminated
as explanations. It changes the waveform substantially (peak sample differences
of 21,344 of 32,768 full scale, same byte length) and buys nothing, so it belongs
in no design.

**A LEVER'S FIRST ARM IS REPLICATED BEFORE IT IS REPORTED.** The 12/12 figure was
caught only because a missing `__main__` guard made a second script re-run all
three arms on import, producing an unrequested replication minutes later on the
same box. A correct import would have published a decoder constant as a working
lever on the strength of one arm. A module another script imports carries a
`__main__` guard; a benchmark that runs on import runs when nobody asked, inside
someone's window.

**A STAND-IN ON THE SHARED GPU COSTS THE LIVE VOICE.** Measured 2026-09-23: the
stand-in's model load ran the device at 89-96 % for about twelve seconds, and
Ryan's three clauses inside it cost **+145 ms** of first-chunk latency each
(710.5, 710.1, 697.7 ms against a 557-563 ms warm baseline) while `lock_wait_ms`
stayed at 0.013-0.075 — separate containers do not share `_model_lock`, only the
device. A bench container's START is the expensive moment, not its requests.

SMALLER IS NOT FREE, AND THE ACCRUAL IS PER CHUNK_SIZE AND PER PHASE. First byte
falls almost linearly with `chunk_size` (p50 360.9 / 469.6 / 585.6 ms at 4 / 6 / 8
on gx10-2). **Do not read the buffer's fill rate off `decode_ms`.** `decode_ms`
times codec-TOKEN generation only (`streaming.py:104-173`; `chunk_start` resets
at `:173` AFTER the yield), while the waveform decode runs in the consumer
(`model.py:994` phase 1, `:1023` phase 2) between the timing tuple's creation and
the re-yield at `:1038`. So `decode_ms / audio_ms` is ~0.69 at every size while
the REAL inter-chunk wall over audio is **0.962 / 0.869 / 0.827**, and the buffer
accrues **0.038 / 0.131 / 0.173** of each chunk's audio — not a constant, and
never 1 minus the decode ratio.

The gap between them is ~90 ms per chunk, and it is PHASE-BOUND. `model.py:953-954`
sets `context_frames = 25` and `min_calibration_frames = max(25, chunk_size)`:
phase 1 re-decodes ALL codes so far every chunk (`:990-996`) and costs ~90 ms;
phase 2 decodes a 25-frame sliding window at constant cost (`:1019-1025`) and
costs ~22 ms. Phase 1 lasts `ceil(25 / chunk_size)` chunks — 7 / 5 / 4 — and the
collapse is visible in the chunk lines at exactly k = 7 / 5 / 4. So a clause's
first ~2.4 s accrue almost nothing at `chunk_size` 4 (+15 ms/chunk) and a great
deal at 8 (+116 ms/chunk), while in phase 2 the two are close per second of audio.
**The cushion difference between chunk sizes lives almost entirely in the first
two and a half seconds of each clause.**

MEASURE THE BUFFER, NOT THE CHUNK. A chunk whose wall exceeds the audio of the
chunk before it is not what the Pi hears; the FIFO holds everything accrued so
far. The quantity that becomes audible is the CUMULATIVE minimum: per request,
the minimum over chunks k of (audio delivered before k) minus (wall from first
byte to k). B.1's two per-chunk underruns re-read that way: at `chunk_size` 6 the
buffer never drained (+56.0 ms) and the per-chunk definition overstated it; at 4
it genuinely drained (-76.7 ms at chunk 10). Count both and say which.

What also falls with `chunk_size` is **slack** — the margin between a chunk's decode and the audio already delivered:
median 82 / 128 / 172 ms. A single slow chunk (495 ms where that arm's median was
215) hides behind 640 ms of audio and does not hide behind 320 ms, so 4 and 6
each produced an underrun where 8 produced none. Judge a `chunk_size` on its
worst chunk, not its median. `setup before generation` is FLAT in absolute terms
(~106-110 ms at every size), so its share grows as the chunk falls: 30 % of
first-chunk cost at 4 against 19 % at 8 (results 72).

**FROM 291 STEP 2, `chunk_size` 4 WAS TRIED ON THE LIVE VOICE AND PUT BACK, AND
THE FILE IS NOT WHERE THIS ENTRY SAYS.** Measured on gx10-2, 2026-10-29, 54
clause pairs interleaved on the live service (results 291 section 6): first
chunk p50 **325.1 ms at 4 against 543.7 ms at 8**, lower at 4 on 54 of 54 pairs,
median paired saving **208.7 ms** — the lever is real and larger than results
78's stand-in figure. The cumulative buffer minimum is **+33.7 ms at 4 against
+144.7 ms at 8** (p10 +25.6 against +129.2), under 50 ms on **54 of 54** pairs at
4 and on 4 of 54 at 8, and two clauses underran at 4 that did not underrun at 8
on the same text in the same window. `chunk_size` is **8**.
Two readings this landing adds to the ones above:
**A LIVE BEFORE-WINDOW IS WORTH TAKING EVEN WHEN NOTHING CHANGES IN IT.** The
container's whole life — 639 real clauses, 2026-10-22 to 10-29, every one at
`steps=8` — gives first chunk p50 560.8 ms (p95 602.3) and **10 underruns**,
worst −954.2 ms. So the live voice at 8 ALREADY underruns, "any new underrun" is
a comparison against 1.56 % and not against zero, and the spikes the service
really produces are an order of magnitude past anything a 25-34 ms cushion
absorbs. A back-to-back arm saturates the device (85-96 % for the window on
gx10-2's own 1 Hz record) and drains a DEEP buffer too: its size-8 underrun rate
was 4/54, 4.7× the live week's. Interleave, and read the paired cushion, not the
counts.
**AND `chunk_size` DOES NOT LIVE IN THE CHECKOUT.** The paragraph above says
`deploy/tts-qwen3-vc/voices.json`; results 119 moved the voice store out of it.
The unit mounts `~/.local/state/hexapod/tts-voices` at `/config:rw` and serves
`--voices /config/voices.json`, so **the live file is
`~/.local/state/hexapod/tts-voices/voices.json`** and the repo copy is a seed
that no request reads. The hot reload is per request and was observed as 108
`Hot-reloaded` lines for 108 requests, with `idx=0 steps` equal to the size asked
for on all 108.

   Separately and always audible: **`PAUSE_SENTENCE_MS = 200`
   (`gateway_voice/tts.py:111`, `PAUSE_CLAUSE_MS = 0`)** is real zero PCM
   emitted after every sentence-ending clause (`session.py:2194`), a design
   constant for prosody with **no env override**. It is not part of the
   574 ms and it is heard whatever the buffer holds.
   Caveat on how much of the 574 ms is HEARD: `t_end_ms` is "handed to the
   socket", not "played", and the Pi normally runs a lead. Modelled over the
   same 588 boundaries the lead runs out at **8.0%** — but that is a MODEL
   assuming the Pi plays from the first byte with no added latency, and
   Pi-side playback was not measured. Longer replies hurt because runs of
   short clauses grind the lead down.
   Before anything overlaps synthesis with playback (task 71), note what the
   Pi actually runs, verified 2026-09-23 04:3xZ from the daemon's own API:
   `GET /api/apps/current-app-status` → `{"info":{"name":"body",
   "source_kind":"installed"},"state":"running"}`, and
   `/venvs/apps_venv/lib/python3.12/site-packages/body-0.8.0.dist-info`. So
   the live client is the in-repo **body 0.8.0**, which DOES clear its
   speaker buffer on cancel (`body/src/body/shell/audio.py:2675`); `rrrobot`
   is installed as the fallback but is not running. **The `session.py`
   comments that cite `~/Repos/RRRobot/.../cortex_client.py` by line are
   stale** — that client does not drain its queue on `audio.cancelled` and
   would keep playing buffered audio, but it is not what is running.

   **CORRECTION 2026-09-24 04:17Z (planning session, docs sweep).** "Clears its speaker buffer on cancel" is true
   and is not the barge's story. Task 83 (results 83, bench/83/gx10-1/
   in-flight.md) measured the barge lag as the 0.5 s decision gate PLUS
   the PCM already in flight in the socket: the cancel frame is ordered
   behind every queued byte on the one FIFO websocket, the Pi's single
   reader thread dispatches text and PCM inline, and its speaker write at
   `audio.py:2861` has no timeout, so at high water the reader is parked
   and cannot read the cancel until the device drains, then reads and
   PLAYS the next in-flight PCM; up to ~11 s can be in flight (8.1 s
   transport + 3.0 s buffer). Body 0.8.4 (a queue handoff so the reader
   never parks; cancelled-run PCM dropped by construction) and a brain
   send-ahead bound are the fix. The paragraph above stays as the record
   of what was believed on 2026-09-23.

   ---

   ***2026-09-23, task 71: THE MARGIN, UNPOOLED. The gap is measured; whether it
   is HEARD is a margin, and the margin has two faults in it with no shared
   mechanism.*** (results 71; this file quotes, it does not measure.)

   **THE MARGIN, WITH ALL THREE TERMS ON THE ROW AND THE `chunk_size` BESIDE
   IT.** What decides whether a boundary is audible is not the first-byte cost
   alone but the cover the previous clause left behind:

       cover = accrual x audio_seconds + pause_s     against the service's first-byte cost

       accrual 0.310 (imported), chunk 8:  break-even 1.89 s -> 1.24 s with pause;  exposure 33/733 = 4.5%
       accrual 0.310 (imported), chunk 4:  break-even 1.16 s -> 0.52 s;             exposure  5/733 = 0.7%
       accrual 0.262 (fitted),   chunk 8:  break-even 2.23 s -> 1.47 s;             exposure 68/733 = 9.3%
       accrual 0.262 (fitted),   chunk 4:  break-even 1.38 s -> 0.61 s;             exposure  7/733 = 1.0%

   **CORRECTION 2026-09-24 04:17Z (planning session, docs sweep).** The 0.310 in the two "imported" rows was
   `1 - 0.69`, and 0.69 was `decode_ms / audio_ms`, NOT the inter-chunk
   wall; the real per-chunk accrual measured from consecutive chunk
   arrivals is 0.038 / 0.131 / 0.173 at chunk sizes 4 / 6 / 8 (results 72
   B.7, the ~90 ms per-chunk phase-1 waveform decode). Neither 0.31 nor
   0.173 is the number to use here: the DIRECT per-pair margin from live
   stamps (0 of 491 boundary pairs at or below zero) is the measurement,
   and every exposure in this table is a model against medians. Task 80
   later found the boundary never bit at all; what Ryan heard was the
   engine's head silence at ceiling cuts and, for barges, the Pi's
   in-flight PCM (task 83).

   A break-even or an exposure quoted **without its `chunk_size`, its accrual and
   its population** is not a number. The first-byte cost on the row is gx10-2's
   median — 0.5856 s at 8, 0.3609 s at 4 — and moves the whole table with it.
   `pause_s` is `PAUSE_SENTENCE_MS = 200` (`gateway_voice/tts.py:111`) — real
   zero PCM generated locally, costing the service nothing, so against a boundary
   it is **pure cover**, and it is on the row: **591 of 733 clauses (80.6%) carry
   `pause_ms: 200`**. Re-run it with
   `uv run python bench/71/gx10-1/margin_by_cause.py`.

   **THE EXPOSURE IS AN EXPOSURE, NOT A RATE — AND IT IS NOT STABLE TO ITS OWN
   INPUTS.** The same data gives **0.7% to 9.3%** depending only on which accrual
   and which population is picked; an earlier 2.9% is the same model on a
   241-clause subset at accrual 0.31, a fifth point inside that range and not a
   separate finding. An estimate that swings by a factor of thirteen across its
   own defensible inputs is not a measurement. **THE MEASURED RATE IS 0 OF 491**,
   tightest margin +0.08 s, and it is what leads; this model is the EXPLANATION
   of that zero, never the evidence for it. Quote the percentage with its three
   inputs, or quote 0/491 instead.

   **THE ACCRUAL IS A PER-BOX FITTED TERM, WITH THE FIT SHOWN — NOT AN IMPORTED
   CONSTANT.** Fitted on this box's own boundary stamps:

       gap = 0.249 + 0.738 x audio_seconds        implied accrual = 1 - 0.738 = 0.262

   **OPEN ITEM: gx10-2's 0.173 does not compose.** Carried over from their chunk
   lines at `chunk_size` 8 it over-predicts our measured boundary gap by
   **+0.67 s at the median**; the older 0.31 over-predicts by only **+0.12 s**.
   (CORRECTION 2026-09-24 04:17Z (planning session, docs sweep): "over-predicts less" does not make 0.31 the
   accrual; 0.31 was never a measured quantity, see the correction above.
   The fitted 0.262 is this box's own and the direct margin leads.)
   An accrual measured on the service's chunk cadence and an accrual fitted on
   the brain's boundary stamps are not the same quantity, and which one the Pi's
   buffer follows is NOT resolved. Refit per box; an imported accrual is a
   hypothesis until it is refitted here.
   A second open item on the same fit, stated with no mechanism offered: the
   intercept is **0.249 s** while our measured first byte is **0.573 s**. If the
   gap were production + first byte those would agree. They do not, which
   implies the next clause's request leaves BEFORE the previous one finishes
   producing — overlap on the path we call serial. It is an item, not an
   explanation.

   **THE TWO FAULTS ARE UNPOOLED, AND THE CAUSE RULE COMES BEFORE THE NUMBERS.**
   Population `tts_trace`, `reason='audio_end'`, `session_id='reachy'`, the 200
   newest traces, 533 consecutive in-reply pairs. A pair is a **TEXT STALL** when
   the next clause's `t_request` delta exceeds the previous clause's
   `audio_seconds` — the brain had nothing to hand over. Everything else is a
   **BOUNDARY** pair, where the text was there and the service's first byte is
   the only thing between the two clauses.

       BOUNDARY   n=491  min +0.08  p10 +0.37  p50 +0.93  max +3.85  at-or-below-zero  0/491 = 0.0%
       TEXT STALL n=42   min -8.06  p10 -4.49  p50 -0.78  max +1.05  at-or-below-zero 32/42 = 76.2%
       boundary, lookahead ON  n=33   p50 +0.91   0/33
       boundary, lookahead OFF n=458  p50 +0.93   0/458

   (The two lookahead rows are a record of 2026-09-23, the one day the feature
   ran in service. Task 84 removed it on 2026-09-24 and there is no ON arm to
   take again; the split is kept because it is what showed the feature moved
   nothing.)

   **THE MEASURED RECORD: 0 of 491, tightest margin +0.08 s.** The service's
   first-byte cost has never once run the buffer dry in this population. **Every
   audible gap in it is a text stall.** A boundary underrun is a TTS-service
   question (`chunk_size`, the lock, the codec's phase-1 re-decode); a text stall
   is a brain question (the cutter, the model's decode rate, the continuation
   request). **Pooling them gives a median that means nothing and aims any fix at
   the wrong layer.** Split by cause first, state the predicate before the
   numbers, and never clean the population by value.

   **WHAT THE MARGIN CANNOT SEE, 2026-09-23 22:xxZ (task 75 Part A).** The
   margin is `audio_N + pause_N - (t_first_chunk_{N+1} - t_first_chunk_N)`.
   A slow FIRST BYTE on clause 0 moves `t_first_chunk_0` later, which SHRINKS
   the gap term and **raises** the margin. So an arm that is worse for the
   listener scores BETTER on this metric, for exactly the reason it is worse.
   Measured: with a `perception.gist` call in flight at the first synthesis
   request, clause 0's first byte costs **+814 ms at p50 and +2,864 ms at p90**
   (in-flight n=12 p50 1395.5 ms against clear n=565 p50 581.6 ms), and the
   boundary margin on the same replies reads HIGHER than the clear arm
   (+1.32 s against +0.84 s p50). **Time-to-first-audio and the boundary margin
   are different quantities and the second is not a proxy for the first.** A
   harm before the robot starts speaking is invisible here by construction;
   read `t_engine_first_byte_ms - t_request_ms` for that, and read it on
   clause 0.

   Two figures from the same read that belong with it. The exposure is **1
   reply in 48** live, not the 1 in 17 a phase-free calculation gives: the
   `SpeechProbe` yield already removes 64% of it, and a 400-shift permutation
   null puts the observed 12 below all 400 shifted grids (mean 33.1). And the
   claim that no gist starts during a reply is FALSE for **8 calls** that began
   0.5-3.5 s into one, every one of them after the run reached FINAL while
   `spoken_ms` showed seconds of audio still to come -- `turns` and
   `speech_outcome` are written at FINAL, so a probe keyed on them cannot see
   the tail of a reply.

   **THE SAME TERM, AND THE CAMERA TOOL IS NOW A SECOND SOURCE OF IT (task 93
   B.1, 2026-09-24, BUILT AND NOT YET DEPLOYED).** Task 88 moved the camera
   tool's describe call to Tier A (`BRAIN_CAMERA_TIER=a`), which is the engine
   Ryan's voice is served from, and it is a bigger call than the gist -- a
   600-token ceiling against 60, behind a 25 s deadline -- with nothing able to
   call it off. `brain/tools/camera.py` now aborts an in-flight look on a NEW
   voice onset, in the gist's own vocabulary (`aborted_for_voice`), and the
   tool result is a fail-soft body so the turn that asked answers from what it
   has instead of waiting out the deadline.

   **THE ABORT'S TEST IS NOT `busy`, IT IS A NEW `seq`, AND THAT IS THE WHOLE
   DIFFICULTY.** The gist fires unbidden, so any busy onset it sees is somebody
   else's. The camera tool is called *inside a run a person's own utterance
   started*, and `speech_onset`'s state stays busy for the whole of that run --
   the end point is `END_FINAL` by default and the run's terminal is after the
   tool loop. An abort keyed on `busy` would fire on every look ever taken,
   with a plausible reason on every row: the "check that measures nothing"
   fault. `OnsetWriter._seq` is bumped by `note_onset` and by nothing else, so
   a higher `seq` than the look started with is a mouth that opened after it.

   **THE EXPOSURE IS REAL BUT SMALL, AND ON TIER A IT IS STILL n = 0.** Over
   all 176 camera tool calls in the store (all of them since 2026-09-06, the
   all-time control is the same 176), **14 (8.0%)** had a `turns role='user'`
   row of a different run land inside the look's own window. That is a FLOOR on
   the onset-overlap rate, not the rate: a user turn row is written at the
   FINAL, which is well after the onset that this abort fires on. And **not one
   of the 8 recorded Tier A looks is after task 88's move** -- they are
   2026-09-13 to 2026-09-18, from the old `detail=true` route -- so "a long
   look now occupies the voice engine" is true of the configuration and has no
   measured instance behind it yet. Read read-only on 2026-09-24 against
   `~/.local/share/hexapod/hexapod.db`.

   **THE BARGE'S TWO STAMPS (task 93 C.1, same date, same undeployed state).**
   `speech_dropped` and `speech_cancelled` now carry `barge_decided_ts` and
   `barge_sent_ts` on this box's clock, plus the measured
   `barge_decide_to_sent_ms` between them, so the span from Ryan's onset to the
   device falling silent is computable against the arrival of the Pi's
   `cancelled` `speaker_report`. **`speech_dropped.ts` is not the decision** --
   it is written after `await self.send(protocol.barge_in())` returns, and on
   one barge of 2026-09-24 that gap was 1,087 ms.

   **MEASURED 2026-09-23 20:2xZ — what the head hold actually costs, and a
   term that expired.** The head hold (`BRAIN_CLAUSE_TRIM_HEAD`, live since
   19:07:21Z **and OFF again since 22:52:13Z the same night**, see results
   74 Part K and task 80: it cut into soft-starting words on Ryan's
   replies; the redesign gathers `onset_ms` with nothing cut and no bound
   on the cut ever existed in the code, `CORRECTION 2026-09-24 04:17Z (planning session, docs sweep)`) drops the engine's leading silence rather than delaying speech:
   over 11 arms at the live knob state every audible sample produced was
   delivered (102,313 in, 102,313 out), and the filler alone produced 27,009
   audible samples and the socket received 27,009. **The hold changes the byte
   count, not the sound.** Its only measured cost on sound is **14 ms** on the
   first audible frame, and **19.8 ms** (474 samples, under one TTS frame) of
   audible tail lost on a cancel that lands past the onset — a cancel on which
   the reply is meant to stop anyway. A cancel while the head is genuinely held
   loses nothing: zero audible samples are produced or delivered, head on or
   off.

   **A TERM THAT EXPIRED AND WAS QUOTED ANYWAY.** Margins for the tool-boundary
   ordering were computed with a 616 ms first-PCM term that carried the trim's
   440 ms TAIL WINDOW. Commit 46a72742 removed that window ("the tail is not
   trimmed by holding") an hour before the figure was last relayed. Only the
   head's 440 ms of audio is held now, 295 ms of wall, so **every margin
   computed off 616 was short by 176 ms** and the reasoned "−52 ms inversion"
   was in fact **+228 ms** at the worst measured corner. A constant that
   survives the commit which invalidates it is the same fault family as a
   population cleaned by value: re-derive a margin after any change to the
   thing it measures.

   **CORRECTED 2026-09-23 16:0xZ — the 42 are NOT text stalls.** The cause rule
   ("the next clause's `t_request` delta exceeds the previous clause's
   `audio_seconds`") measures the PREVIOUS CLAUSE'S SEND TIME, not text. On the
   serial path `t_request_{N+1}` IS `t_end_N` (0.0-0.4 ms apart on every
   boundary of two live replies): `_run_queue` (`session.py:2894`) cannot start
   clause N+1 until clause N's `_speak` (`:2911`) returns, and `_speak` ends
   awaiting `_send_frames`. In all seven measured gaps the model had finished
   the whole reply 14-51 s earlier, completion tokens in the gap were 0, and the
   engine read Running 0 / Waiting 0. The mechanism is the gateway blocked in
   `await websocket.send_bytes()` on a bounded downstream buffer (~8.6 s ceiling
   over 200 replies, 13 of 200, long replies only); the tell is `produce_ms`
   exceeding `audio_seconds` on the blocked clause. The class is **GATEWAY
   SEND-BLOCKED**. Consequence for this invariant: the margin's terms are all
   production-side, so **once the gateway runs ahead of realtime the margin is
   not the Pi's buffer and cannot indicate an audible gap** — `0/491` is a
   measurement of the production pipeline, not of what a listener heard.

   **AND THE LOOKAHEAD DID NOT MOVE EITHER OF THEM.** +0.91 s p50 on 33
   boundary pairs with it on against +0.93 s on 458 with it off, 0 underruns in
   either. The brain-side feature was correct and gained nothing, because the
   TTS service holds `_model_lock` across the whole synthesis (results 72):
   **the lock is not the cause of the 560 ms — it costs 0.05 ms with one
   request in flight — but it is exactly what blocked the lookahead's GAIN**,
   since the lookahead is the thing that would put two syntheses in flight.
   Those two sentences are both true and must not be collapsed.

   **AND THE FEATURE IS GONE: TASK 84 REMOVED IT ON 2026-09-24.** It was
   parked at `BRAIN_CLAUSE_LOOKAHEAD=0` from 2026-09-23 and the park closed
   rather than reopening. The reason is structural and was measured on the
   other box, not argued here: results 78 Part C (`docs/results/78-tts-standin-levers.md:317-348`,
   "Why the lock cannot be narrowed at all") read the engine's own objects and
   found **one model per process holding one `PredictorGraph` and one
   `TalkerGraph`, built once and handed to every request**, with
   `TalkerGraph`'s single `static_cache` wiped by `prefill_kv` at the START of
   each request — so a second request beginning wipes the first's entire
   autoregressive KV state mid-decode. The whole-generation `_model_lock` is
   therefore load-bearing and cannot be narrowed at all; results 78's
   conclusion (`:467-482`) is "**the brain's clause lookahead cannot gain from
   concurrent TTS requests against this engine as built** … results 71's park
   therefore closes for the single-process case: no gain is available there
   and none should be sought." Results 71 §17 (`docs/results/71-clause-lookahead.md:855-950`,
   the 23:50Z bullet) says the same from this box's side: "the park CLOSES for
   the single-process engine". **The one route left is named and not
   recommended** (results 78 `:483-502`): a second TTS process, ~5.6 GiB of
   GPU memory plus contention, whose benefit is "**not measured and must not
   be assumed**". If it is ever taken it is a new design and not this code,
   which no longer exists.

   **What the tree looked like before the removal, for anyone reading a commit
   of that week:** `_start_worker` branched on the knob and spawned either the
   serial `_run_queue` or a producer/sender pair, with `_run_queue` left
   unedited beside them. After the removal there is no branch: `_start_worker`
   is `session.py:2212` and spawns `_run_queue` (`:2269-2286`, its gate the
   await at `:2282-2283`) and nothing else. (The `:2353` / `:2894-2909` /
   `:2905-2906` numbers this paragraph used to carry were already stale before
   the removal — read at `9df9640d` on 2026-09-24 the branch was at `:2426`,
   the loop at `:3037-3052` and its gate at `:3049-3050` — and results 71 §2
   carries the same stale `:2353`.)
   **At chunk_size 8 the lookahead's problem was a 3 percent tail, a different
   feature from the one rolled back.** (The "3 percent" is the 241-clause
   reading of a MODEL whose range on the same data is 4.5% to 9.3% at
   chunk_size 8; the load-bearing half of that sentence is *a different feature
   from the one rolled back*, which does not depend on the constant at all.)

9. **The quiet gate is three clauses read in one call**, bounded by the
   engine's serve line: no non-terminal run, no engine-side ERROR since
   the engine last began serving (never a designed `AmbientAborted`),
   and the engine answering `/v1/models` (CLAUDE.md).

10. **The STT's endpointing stays off, and `chunk_size` is not a knob.**
    `--asr.endpointing.enable=false` in `deploy/stt-nemo-speech.service` is
    load-bearing: with it on, the recogniser finalises at the **first** internal
    pause. Measured on a clip whose content is known by construction (three
    words separated by 600 ms of silence): `Alpha Bravo Charlie` at WER
    **0.000** with it off, `Alpha. Brav` at WER **0.667** with it on — cut
    mid-word, third word lost (results 87 arm 5). Task 04 Part E reached the
    same conclusion from the other direction. `--asr.streaming.chunk_size` is
    accepted by the argument parser and **has no effect at all** — 0.08 and 1.0
    both leave the engine at `step=160ms` (results 87 arm 4); the step is
    `(center + right) × 80 ms` and nothing else. Symptom of getting this wrong:
    sentences truncated at a breath, or a "chunk size" experiment that returns a
    clean null. Check: the recogniser's creation line, printed on the first
    request, reads `left=70 center=1 right=1 attention=72 step=160ms`; and a
    stream of speech followed by silence with **no commit** returns no final.

11. **Transcription's share of the turn is the brain's commit decision, not the
    STT.** The service's reply to `commit` is a constant **~41 ms** (results 82
    B.2 and B.5, and results 87 arm 1 — three independent runs across two
    processes), with WER 0.000 on the bench set. The final comes back only in
    reply to `input_audio_buffer.commit` (`stt.py:18-21`), so end-of-speech to
    final is `eos_to_commit_ms` + ~41 ms, and the first term is the brain's
    endpointer. **That term is still unmeasured** — it lives in the ledger's
    per-turn marks (`gateway_voice/marks.py:95-108`) on whichever box runs the
    brain, and results 82's Part A is open pending gx10-1's read. Do not budget
    the 0.015 s or the 0.136 s from `stt.py:43-44`: the first is refuted by the
    41 ms, the second has stale provenance and the attempt to replace it was
    retracted. A **lower bound** on what a faster endpointer could buy is the
    ledger's `eos_to_commit_ms` minus ~60 ms, and only for the two-thirds of
    utterances whose partials carry the complete text — for the other third the
    last word is not in the partials at all (results 87: the same four of twelve
    at every setting tested).

12. **The GPU's decode takes the DRAM bandwidth, and no CPU instrument
    sees it.** gx10-1 is one 121 GiB unified pool with no separate VRAM,
    so `VLLM::Worker` decoding and the CPU compete for the same memory.
    **CPU work that touches FRESH ANONYMOUS memory runs up to 3x slower
    while the engine decodes**, because what is bandwidth-bound is the
    kernel ZEROING the new pages rather than the copying of data: the
    6.2 MB frame the crop bench reuses stays in cache, and the cost that
    moves is the ~1.1 MB of fresh anonymous pages faulted per call (280
    minor faults). Task 97's sweep put it as user time invariant and
    system time tripling, 0.33 → 0.78 ms per call; this file's own
    re-measure on 2026-09-24 has system time 0.25 to 0.90 ms per capture
    on the faulting rig against 0.00 to 0.05 on the non-faulting one,
    with user time moving too (0.45 to 0.82), so read the SPLIT as the
    signature and not the invariance of either term. Work on an
    already-faulted heap barely moves. Perception's tick runs
    concurrently with engine decode **by design**, so this is a property
    of the robot's normal operation, not of a bench. Symptom: a CPU-side
    wall-clock budget that fails intermittently with every CPU
    instrument reading clean. **`/proc/pressure/cpu`,
    `/proc/pressure/memory`, `/proc/pressure/io`, the load average and
    `free` all read unchanged through every failure** — the memory and
    io files sit at 0.00 with every reclaim counter at zero, so they are
    not the better instrument either; they are a negative control, and
    a failure that shows them clean is what rules load out. Check,
    either of two and neither of them a PSI file: a **3 × 16 MB
    pre-faulted memcpy** (about 2 ms, stdlib only, no GPU dependency),
    which reads 28 to 41 GB/s with the engine quiet and 5 to 15 GB/s
    while it decodes; or **`nvidia-smi
    --query-gpu=utilization.gpu,power.draw`**. Measured 2026-09-24
    21:18–21:23Z (task 97 Part C, `bench/97/gx10-1/`): the same
    60-capture loop in a fresh process, fired inside the engine's own
    natural decode bursts, crossed its 2.0 ms p95 ceiling **5 times in
    10** on a rig that faulted 279 pages per call and **0 times in 50**
    on one that faulted 4.1. Fix taken: none in the code the robot runs
    — production's `MintCrops._run` pops each job and frees the arrays,
    so the allocator recycles and no page is fresh. The TEST's rig was
    made to drain the same way, and the assertion was left
    unconditional: a load, a bandwidth or a GPU threshold on it would
    all retire the signal the same way (task 97 C.2 ruling 1).
    *A caveat on the second instrument, from the same measurement:
    `utilization.gpu` is WEAK for this. It read 91 to 96 % both when the
    engine was decoding hard (50 to 58 W, memcpy 7 to 12 GB/s) and when
    it was barely working (18 to 21 W, memcpy 28 to 41 GB/s), and the
    crop's tail followed the BANDWIDTH, not the utilisation. Read
    `power.draw` beside it; the memcpy is the one that needs no GPU
    query at all.*

13. **gx10-1 is big/LITTLE, 1.89x apart, so any CPU bench on this box
    names the cores it ran on.** `cpu 0-4,10-14` are Cortex-A725
    (`CPU part 0xd87`) at 2.808 GHz; `cpu 5-9,15-19` are Cortex-X925
    (`0xd85`) at 3.9 GHz. Measured 2026-09-24 (task 97 Part C): a
    pure-Python ALU loop 0.157 s against 0.083 s (**1.89x**), a 32 KiB
    L1-resident copy 75.4 against 111.2 GB/s (1.47x), and perception's
    crop 1.277 ms p50 against 0.559 ms (**2.29x**) — the real work's
    ratio is larger than either micro-bench's, so neither predicts it.
    A 16 MB memcpy does **not** see the split at all (26 against 30
    GB/s): it is a DRAM instrument and DRAM is shared, which is the
    same fact invariant 12 rests on. Symptom: a timing test that fails
    for a reason nothing in its own output explains, on a box whose
    scheduler happened to place it. Check: `taskset -c 0-4,10-14`
    against `taskset -c 5-9,15-19`, and `grep 'CPU part' /proc/cpuinfo`
    for the mapping — `lscpu` prints both models and no mapping.
    *CORRECTION to the reading this entry was written from. Task 97's
    Part C summary said the crop test "fails 3/3 pinned to the little
    cores and passes 3/3 on the big". Re-measured on 2026-09-24 under
    the DRAINED rig with the GPU quiet it PASSES on the little cores,
    3 of 3, p95 1.29 to 1.31 ms against a 2.0 ms ceiling; and even the
    old RETAINED rig passed there 3 of 3, at p95 1.67 to 1.71 ms. Little
    cores alone do not fail it. They spend about half the margin, and
    what spends the other half is invariant 12.*

14. **The last `ALIGN_HEAD` tokens below every block boundary cannot
    reach that boundary and pay the next one instead.**
    `align_filler(0)` is the empty string, so a base that is not
    already on a boundary cannot be moved at all without paying the
    filler's header first; `align.py:581` therefore aims at the first
    boundary strictly **above** `base + overhead + 1`, while
    `align.py:552-565` returns a base already on a boundary unpadded
    and with **zero slack**. (Those two lines were `:536` and
    `:518-520` before the 2026-09-25 log-line patch below moved them;
    `a23ebcb0`'s message and `bench/104/gx10-1/align-sweep.py` quote
    the old numbers.) `ALIGN_HEAD` costs **34 real tokens** on
    Tier A, read as total − base − filler words off live alignment
    lines with three different filler counts (1551−1517, 1569−1535,
    815−781, all 34; `a23ebcb0`, and all 37 distinct lines in the
    2026-09-25 log tail read 34). At `block=1600` that is a **34-token
    window in 1,600 (2.1 %)**, and a base landing in it costs **+1,600
    cached prefix tokens on every turn** for as long as the prompt sits
    there. Because `block > head` on the box, production can lose at
    most one block; the four-block step the tests see is an artefact of
    their `block 8 < head 26`.
    Symptom, and the reason this stayed latent: **the log line could
    not show it.** `align.py` and `assembly.py` printed base, total,
    filler words and padding and **neither the block nor the boundary
    that was passed**, so `13412 -> 14400` and `14380 -> 16000` are the
    same shape of line and only arithmetic against a block size the
    line does not carry separates them; a landing was verified by
    PREDICTING the numbers and reading them back, and a test was the
    only instrument that ever saw a boundary round the wrong way.
    Check (2026-09-25, observability only, no alignment decision
    changed): both lines now carry `block N, skipped K, slack S`, and
    `skipped > 0` is a WARNING naming how far under the boundary the
    base sits, what `ALIGN_HEAD` cost, and **how many tokens to trim to
    seal at the lower boundary instead**. `skipped` is measured against
    the lowest boundary the call could have reached — the next multiple
    above the base, or the caller's `minimum` when that is higher, so
    `SessionHistory.seal`'s floor (`history.py:1810`) does not read as
    a skipped boundary. The 04:04:01Z boot read `skipped 0` on all
    three of its seals (`13688 -> 14400`, `14527 -> 16000`,
    `16785 -> 17600`) with **677 tokens of slack** on the bootstrap.
    Fix: none is owed while `skipped` reads 0; the number to act on
    when it does not is the `TRIM` on the warning.
    *2026-11-08 (brief 405, gx10-2's read of gx10-1 on 232f597d): UNDER A
    BLOCK SMALLER THAN THE HEADER, THE SEARCH ITSELF COULD NOT LAND.* Under
    Gemma 4 (block 32, `ALIGN_HEAD` 33) the boot seal failed at 04:29:12Z
    ("10 token counts did not reach a multiple of 32 ... (started at 14846,
    last count 14910)"), the unaligned prefix was served until the boot
    probe's retry 120.6 s later, and reseals failed the same way at
    03:48:41Z (24125 -> 24191) and 04:24:59Z / 04:29:08Z (23454 -> 23518).
    The live `/tokenize` (127.0.0.1:18300, bench bodies) REFUTED the
    tokenizer-merge reading: all 63 `ALIGN_WORDS` cost one token in every
    position on three bases, a letter costs one, a digit TWO, and the
    filler's closing newline costs one. The fault was the search's own
    arithmetic. It aimed at `base + head + 1` without the newline, so the
    two residues where that sat on a boundary (29 and 30 of 32, one seal in
    16) overshot by one. It then estimated a word as
    `(count - base) / words`, which carries the 33-token header (35 a word
    at one word), so it crept 1, 2, 3, 4, 5, 5, 4, 3, 2 and ended two short.
    A one-token-per-word double reproduces all three live lines to the
    token. 395's fixture left the newline free, which is why it passed.
    Symptom: "token counts did not reach a multiple of N" on the boot line
    (worded "Tier A /tokenize is unreachable" until 405) or on "history:
    the reseal failed". Check: `/health.prefix_alignment.search.failures`
    0 and `filler.measurements` 1. Fix (405): the filler is measured once per
    tokenizer (`align.measure_filler`, 65 counts: the header alone, then the
    cycle and its wrap; logged once as "prefix filler: measured once
    against ..."). The first estimate adds the measured closing cost. The
    slope is marginal, never header-weighted. The last steps walk one unit
    inside a block-bounded budget (`MAX_ALIGN_ITERS` = 10 estimates + 64).
    Live against the same tokenizer every residue of 32 lands in 3 counts
    (base, header, one filler) where the old search took 3 to 12 and failed
    two. Any engine swap's first boot should show the measurement line once,
    and `search.retargets` stays near 0.

15. **A turn that produces NO words is not slow; nothing in this file's
    latency instruments can see it, and it is looked for FIRST.** The
    limit case of a slow turn is a turn that never answers, and it looks
    like nothing at all: no `ttft_ms`, no `uncached`, no leg table, and
    a transcript that reads as silence. Recorded here because it
    happened, on 2026-09-28, to every turn the robot took.
    Cause of that instance: **a value crossing between two components
    under one NAME and two TYPES.** `ContextAssembler.tz` is a zone
    NAME (`assembly.py:705`, `tz: str = DEFAULT_TZ`,
    `"America/Vancouver"` from `blocks.py:50`) because `render_now` and
    the Now block call `ZoneInfo` themselves; `SessionHistory.tz` is
    `datetime.tzinfo | None` (`history.py:1024`) and goes straight to
    `datetime.fromtimestamp(epoch, tz or datetime.UTC)` in `line_stamp`,
    `line_day` and `day_label` (`history.py:716-739`, called from
    `:1306-1317` behind `if history_line_stamps():`). Task 110 B.5
    joined them with `tz=self.tz` at `assembly.py:890`, so every turn
    raised `TypeError: tzinfo argument must be None or of a tzinfo
    subclass, not type 'str'` inside `build()` -> `refresh_history`,
    **before a single token was requested**.
    Symptom, in three places, in the order they are cheap:
    (a) **`runs`: the LATEST state per `run_id` is `ERROR`** and
    `runs.error` carries the exception's one line. Six of six in the
    window, nothing else beside them.
    (b) **`turns`: an assistant row of `length(text) = 0` stamped 1 to
    178 ms after its user row.** A turn that reached the engine cannot
    answer in 1 ms, so a zero-length reply within a few hundred
    milliseconds is a turn that died before the first token -- prompt
    assembly, not the model, the voice path or the network. (A
    zero-length assistant row alone is only the SILENT marker,
    `compaction.py:43-52`; it is the millisecond gap that discriminates.)
    (c) **a ledger event that STOPS.** `history_reseed` fires 0.25 to
    0.74 s after `brain_started` on a healthy boot (27 of the 30 boots
    before the landing) because both seal callers write the row only on
    success. It did not fire on **ten consecutive boots over 189,953 s**
    -- nine of them deliberate publishes with step lines that read the
    child pid and the knobs and never asked for this row.
    Why it survived as a warning: `app.py:2808-2813` and
    `app.py:3891-3895` (`reseal_history`, docstring "Never raises") both
    catch `Exception` and log one `log.warning` -- correctly, since a
    failed seal is not a failed brain -- so the fatal defect existed only
    as **48 `WARNING brain.app:` lines in `brain.log`** (45 "context:
    prefix warm failed", 3 "history: the pre-warm seal ... failed"), the
    first stamped 46 ms after the landing boot. `brain.log` carries
    transcripts and is read by counts or a named field, so nobody reads
    it looking for surprises. **A caught exception that keeps a component
    alive needs a durable, countable sink of its own.**
    Checks, runnable, both read-only (`mode=ro`):

        -- (a) any turn that ended in ERROR, latest state per run_id.
        -- Healthy is NO ROWS. Substitute the window.
        SELECT r.session_id, r.state, COUNT(*), MIN(r.ts), MAX(r.ts),
               substr(replace(r.error,char(10),' | '),1,160)
          FROM runs r
          JOIN (SELECT run_id, MAX(id) AS mx FROM runs
                 WHERE ts >= '<from>' AND ts < '<to>' GROUP BY run_id) g
            ON r.id = g.mx
         WHERE r.state = 'ERROR'
         GROUP BY r.session_id, r.state, r.error;

        -- (c) every boot's own history_reseed row and its lag.
        -- Healthy is a sub-second lag on every row.
        WITH b AS (SELECT ts, json_extract(json,'$.pid') pid FROM ledger
                    WHERE json_extract(json,'$.event')='brain_started'
                      AND ts >= '<from>'),
             r AS (SELECT ts FROM ledger
                    WHERE json_extract(json,'$.event')='history_reseed')
        SELECT b.pid, b.ts AS boot,
               (SELECT MIN(r.ts) FROM r WHERE r.ts > b.ts) AS next_reseed,
               ROUND((julianday((SELECT MIN(r.ts) FROM r WHERE r.ts > b.ts))
                      - julianday(b.ts)) * 86400.0, 2) AS lag_s
          FROM b ORDER BY b.ts;

    (`event` lives inside `ledger.json`; `WHERE event=...` is an error,
    not an empty result.) Fix taken: convert at the boundary,
    `tz=ZoneInfo(self.tz) if self.tz else None`, neither declaration
    moved. Confirmed at the 2026-09-28T04:12:54Z brain restart (child
    2855486): the boot's `history_reseed` row back at 0.74 s, and 22
    FINAL / 7 ABORTED / **0 ERROR** across 54 turns at the 04:57:40Z read.
    Established by `docs/results/111-phase-5-carried-items.md` §9, which
    carries every query with its read time.
    The generalisation, for a migration: **a value that crosses between
    two components converts AT THE BOUNDARY, and a shared parameter name
    is not a shared type.** And **a feature behind a knob is tested in
    the cell the knob-ON production path occupies or it is untested** --
    twelve tests exercised the caller with the knob off and a whole file
    exercised the knob on with the caller bypassed; their product, the
    live configuration, was never run.

16. **A SYNCHRONOUS HTTP CLIENT CALLED FROM THE EVENT LOOP IS A LATENCY
    FAULT ON EVERY TURN, AND ITS TIMEOUT IS NOT THE BOUND IT READS AS.**
    Measured on gx10-2, 2026-10-13 (results 166, `bench/166/loop-stall.json`):
    with the decision client's `urllib` call made from the brain's loop, a
    10 ms ticker beside 200 calls delivered **5.4 %** of its ticks and the
    worst gap was **1,309.59 ms**; off the loop with the same engine and the
    same calls, **100 %** and **12.32 ms**. Per decision the stall was **p50
    130.2 ms** — the engine's own p50 109 ms plus the socket work — and it was
    paid by whatever else the loop was carrying: a turn in flight, the voice
    gateway, every HTTP route. Nothing in this file's instruments can see it,
    because the turn's own legs are all inside the engine and this time is
    spent before and after them.

    **AND THE TIMEOUT WAS PER SOCKET OPERATION, NOT TOTAL.** `urllib` hands
    `open(req, timeout=T)` to the CONNECTION, so connect gets T and each read
    gets its own T; a peer that accepts and then dribbles one byte at a time is
    bounded by **nothing at all**, because every byte resets the timer. A
    docstring at the call site had asserted "THE BUDGET IS TOTAL" for as long
    as the client existed. The honest forms: a total deadline on the monotonic
    clock enforced by the caller's own wait, and a test with a peer that
    accepts and never finishes — which is the only way to tell a bound from a
    timeout that merely usually fires.

    Two readings that mislead here, both found in the instruments built to
    catch this: a ticker that appends a timestamp when it RUNS measures no gap
    at all across a stall it was never scheduled during (observed: 11.06 ms
    reported across a 1.25 s stall), so the robust instrument is **delivery**,
    observed ticks over expected, which a stall cannot hide from; and a worker
    thread notes its own failure reason BETWEEN its caller's ticks, so a
    consumer reading the counter delta across its own call sees nothing move
    and cannot tell a silent failure from a success.

    The consequence worth carrying into the next migration: **once the call is
    off the loop, the budget's SIZE costs the loop nothing**, so it becomes a
    service-quality knob instead of a latency-on-his-turns knob. Before, raising
    it made the stall worse in direct proportion.

    **2026-11-24 (616, gx10-2): THE 04:00 REBUILD WAS STILL ON THE LOOP, AND A
    HOLD UNDER 200 MS INSIDE A REPLY WAS INVISIBLE.** `loop_watch` named a
    297 ms hold at 11:00:00Z in `tokenizer._post`: `context.prelude._realign`
    ran `assembler.align` (nine `/tokenize` POSTs that minute) on the loop,
    while the tokenizer's own docstring said the rebuild was off it. It now
    measures on `asyncio.to_thread` (`prepare_prelude`) and installs on the
    loop; every other `tier_a_counter` caller already did, and the seal's
    stale-base count is read off `AlignedPrefix.counted_by` when the counter
    renders the same prompt. **The check:** the watch's in-reply rows,
    `ledger` `source='scheduler'`, `$.event='loop.reply_hold'`, one per hold
    of one audio block (32 ms) or more from a reply's rise to its last audio,
    grouped by `$.frame`; a 200 ms WARNING says nothing about the holds a
    reply's audio is late by.

    **2026-11-24 (618, gx10-2): THE DECIDER AND THE LIVE BLOCKS READ ON THE
    LOOP.** `loop_watch` held the loop 257 ms at 16:13:59Z in `store.query`
    under `read_curiosities` <- `topics.live` <- `mind_say`'s `due_for`; since
    11-22, 64 of its 200 ms WARNINGs framed a `store.py` line, 52 of them
    under `read_curiosities` (28 by `due_for`, 19 by the scene bind; 1,672
    rows, 1.6 MB of JSON: 8 ms of SQL, the rest decode and the collections
    it sets off), and 17 of 616's 61
    `loop.reply_hold` rows were `own_line.ended_after` inside a build. Not an
    index: the plan is the key's own autoindex. Now `SayTask.tick`'s reads,
    the scene bind (`bind_event`) and `_pass_once`'s stamps are awaited on
    `asyncio.to_thread`, `state.rest` is served from `RestScalar.rest_row`,
    and `RunEngine._take_ahead` reads the live blocks before each build. **The
    check:** the same two groupings; `history.HistorySource`'s reads inside a
    build are still on the loop.

    **2026-12-08 (895): THE LAST TWO NAMED HOLDERS THAT WERE PLAIN BLOCKING
    CALLS LEAVE THE LOOP.** 885c's three-hour read (the 892 boot, 05:18:04Z to
    08:18:04Z) still named `home_assistant.request` and `align._scrape_metrics`
    twice each, about 200-500 ms a hold. `HomeAssistantClient.request` now
    sends through a sync `httpx.Client` on `asyncio.to_thread` (the client is
    opened on that thread too); the warm's AFTER `/metrics` reading, which
    `row_provider` took inside the gateway's row write on the loop
    (`ROW_TIME_TIMEOUT_S` 0.5 s, the hold's ceiling), is taken by the
    provider's `prefetch`, which `stream_turn` awaits on `asyncio.to_thread` at
    the same moment (last token in hand, row not yet built). Same answers,
    errors, timeouts and ledger fields. **The check:** the watch's frames for
    either name; `tests/rules/test_895_the_last_two_holders_leave_the_loop.py`
    (798's `on_the_loop`, and a ticker beside a 0.5 s fake).

    **2026-12-08 (896): EVERY WAIT BETWEEN ADMISSION AND THE REQUEST IS A
    LEG.** On his >= 1 s turns, `turn_admitted` -> `turn_request` held
    1,063-1,657 ms that 667's four legs did not name. The `commit_to_submit`
    row now carries `admitted_ms` (admission to the first `turn_request`
    row's append) and, in the same `legs` dict, the legs that partition it
    (`turn_rows.COMMIT_TO_SUBMIT_SPAN_LEGS`: admit, recall wait, late wait,
    invited wait, presence wake, history gate, setup, ahead, assemble,
    request row, writer queue, request write), one `time.monotonic`
    stopwatch (`engine._SubmitLegs`), contiguous, so they sum to the span.
    Since 798b the `turn_request` row is written on the store writer, behind
    every write queued before it: its `ts` is the writer's, not the
    request's, so `writer_queue_ms` is time the request did NOT wait. The
    `commit_to_submit` row is written on the writer right after it, to read
    that queue. The four 667 legs keep their meanings and overlap these.
    The gateway's pool lease comes after the row and is not in the span.
    **The check:** `tests/rules/test_896_every_wait_before_the_request_has_a_leg.py`
    (a 200 ms fake on each wait lands under its leg; the sum equals the span
    within 5 ms).

    **2026-12-08 (905): THE WARM'S BUILD READ ON THE LOOP, AND HIS READS
    WAITED BEHIND IT.** 9 of 10 slow voice turns carried 878-1,869 ms in
    `ahead_ms`, 7 inside 21:54-22:02Z, after 900 started a seal and a warm at
    every reply landing, while the reply plays. The turn's reads take no
    seal's lock (`_take_ahead` never takes `Brain._prefix_lock`) and no store
    writer's lock (491's WAL read connections); the seal's `_prefix_lock` is
    NOT what they wait behind. Its store work is: `warm_prefix`'s
    `assembler.build(WARM_TEXT)` read every live block on the loop (no reads
    taken ahead), so his reads, done on their worker, could not resume the
    turn until the warm's build gave the loop back (up to three passes a
    warm). The warm now takes its reads on a worker
    (`assembly.read_ambient`, the same `take_ahead` a turn uses) and builds
    from them; same reads, same render. `commit_to_submit.legs` carries laps
    inside `ahead_ms` that sum to it (`context/ahead_laps.py`):
    `ahead_wait_ms` (the executor's queue), `ahead_<read>_ms` per read,
    `ahead_other_ms`, `ahead_return_ms` (the loop busy). **The check:**
    `tests/rules/test_905_his_reads_do_not_queue_behind_the_seal.py` (a fake
    seal's warm read held 1 s: `ahead_ms` stays at its usual figure; the
    laps sum; the prompt is byte-equal).

    **2026-12-08 (906): THE AGENDA'S GROUNDS ARE READ ONCE, OFF THE LOOP.**
    At 21:55:32Z the subconscious pass held the loop 143.6 s: `filed_by_met`
    -> `want_mark` -> `agenda.load` -> 887's `talk_items.stamp` read every
    cited turn of every finding item one `store.query` at a time (`_query`
    x5,548). `pass_once` now awaits the mark and filing
    (`_filed_off_loop`) and the thought's effects (`apply`: attention's
    connect, its curiosity read, 1,031 ms at 21:54:27Z) on
    `asyncio.to_thread`, and `InnerLife._pass` builds its turn there (its
    frame's `agenda.raised_block`). The stamp resolves all unstamped items
    against `talk_items.OnePass`: turns by id and keyed rows are learned in
    passes and read in one `IN` per table, so 500 items of 20 grounds cost 2
    reads, not 11,000. A relief landing's converse bid, named here as still
    on the loop, left it in 908. **The check:**
    `tests/rules/test_906_the_agendas_grounds_are_read_once_off_the_loop.py`
    (the read count, 798's `on_the_loop`, a ticker beside a 0.5 s mark, and
    the census of loop-run code reaching `agenda.load` or `telling._grounds`).

    **2026-12-09 (908): THE LAST AGENDA LOADS LEAVE THE LOOP; THE WARM'S
    READS ARE HELD TO THE STOP.** (a) A relief deliberation's landing
    (`Activities._relief` -> `_relief_landed`) offered its converse bid
    (`_converse` -> `_bid` -> `agenda.offer` -> `agenda.load`), matched a
    research title (`_enrich` -> `topics.match` -> `read_curiosities`) and
    read the goals on the loop. 618's split: the landing is awaited on
    `asyncio.to_thread`, and the goal step it chose (`_step` sets
    `_step_owed`) is started on the loop from its result
    (`_start_owed_step`). 906's census allows two routes now, and names why
    each reads nothing on the loop: `MomentTask._tick_read_ahead`,
    `SayTask._land`. (b) gx10-1 12-09 03:14:27Z: the stop overran its 3.0 s
    at `stop.warm_memory`, the first since 892. 905's warm reads
    (`read_ambient`'s worker) were no holder's: a warm cancelled at the stop
    left its thread running. They are the holder `warm`'s now
    (`Brain._warm_reads`), awaited at the end of the `warm` step inside the
    budget, and refused (`HolderStopped`, never read on the loop instead)
    once that stop has begun. **The check:**
    `tests/rules/test_908_the_last_agenda_loads_and_the_warms_reads_stop.py`
    (798's `on_the_loop` on the bid, the match and the goals; the step's
    task started on the loop; a warm read in flight at shutdown made before
    `stop.store`; one after the stop refused); the proof is the next
    restart's stop inside its budget.

    **2026-12-09 (910): THE PAUSE MAKES THE COMMIT'S LOOKUP, AND THE COMMIT
    REUSES IT.** 901's tally: a kept speculation reaches first token in
    358-781 ms against about 1,300, but 2 of 19 were kept; the tail that
    differed held the COMMIT's own warm lookup on his final words
    (`LateContext.start`'s `_legs_look`), started after the commit and
    landing 34-374 ms later. At the pause the same lookup (the same function
    and query) is made on his words so far (`LateContext.pause_lookup`;
    the stable partial's leg on exactly those words is it already), and the
    speculation's request leaves when it lands (`_pause_lookup_landed`,
    after recall), its result in the pause's tail. At the commit, his words
    the pause's and no 779 other reading, that lookup is the turn's and no
    second is made (`_pause_reused`); otherwise it is dropped and the commit
    looks up afresh. His speech resuming or the commit arriving first ends
    the speculation as before. `commit_to_submit.speculation` carries
    `started_at` (ISO UTC, wall clock, when the request left), `pause_lookup`
    (the lookup's id) and `pause_lookup_ms` (what its wait added to the
    start). **The check:**
    `tests/rules/test_910_the_pause_makes_the_commits_lookup.py` (one lookup
    and kept; changed words and another reading look up afresh; a 200 ms
    lookup delays the start by no more than its own time). Rider: 898's
    overheard reading (`read_spans`, an `epoch` parse that held the loop
    210 ms at 06:21:28Z) is made on the moment's worker
    (`Gate.ahead_of_tick`), weighed at the tick's instant
    (`overheard_talk.damper_of`);
    `tests/rules/test_910_the_overheard_reading_leaves_the_loop.py`.

    **2026-12-09 (917): THE LAST NAMED HOLDERS, AND WHAT IS NOT THE CODE'S.**
    The hold lines of 12-09 after the 11:56Z landings (25 in 4.7 h, about
    5 an hour) named `state.rest`'s write under `RestWatcher.tick` (x4: a
    `store.set` waiting on the store's lock behind the writer), the
    subconscious's `read_curiosities` under `_standing` (x2), its warm guard
    and cursor write, the STT stream's read writing the diarization row
    inline, and at boot `embed.load` (x2) and the camera median. Each moved:
    the rest row and its ledger row, the diarization and `mic_ingest` rows
    on the store's writer (`write_off_the_loop`); `Subconscious.run`'s
    `check_warm`, `settle_attention`, `read_rows`, `pass_once`'s
    `_pass_reads` and `_standing`, the mull's two opening reads, and
    `Brain.start`'s embedder and camera median on `asyncio.to_thread`. The
    body socket (`/robot`) builds its checkers on a worker at connect
    (`frames._validators`' first use imported jsonschema on the loop,
    219-1,170 ms after three boots), and checks and decodes a frame of
    64 KiB or more there. 917b: a voice socket's close awaits its own rows on
    the writer (a closed socket's `mic_ingest` was missing when `aclose`
    returned), and a small `/robot` frame is checked on the loop (a hop per
    frame let a close cancel a frame already read). **THE REST IS NOT WORK ON THE LOOP.**
    Every other socket hold (`_read_ready__data_received`, `_read_from_self`,
    selector `register`/`unregister`, `stt.push`'s and `server._serve`'s
    socket `write`) shows the loop's thread running 3-16 ms of CPU across a
    200-310 ms hold: it was waiting to run (the GIL behind the brain's worker
    threads, or the box's scheduler), not reading. Only a separate process
    for the voice path removes that wait from his audio. **The check:**
    `tests/rules/test_917_the_last_store_calls_leave_the_loop.py` (798's
    `on_the_loop` on each moved path; a 256 KiB frame decoded and checked
    off the loop; the census `tests/rules/store_call_census.py` over every
    coroutine and loop callback, its 96 allowed roots named BOOT, TURN,
    OWED or a route's reason, red with the rest watcher's write restored).

17. **A ROBOT-INITIATED TURN SUBMITTED ON THE PERSON'S SESSION PAYS A COLD
    PREFIX, AND IT IS 7.1x HIS OWN TURNS.** Measured 2026-10-14 over 89
    `trigger='proactive'` bids since 2026-10-05 against his 191 voice turns in
    the same hours (gx10-1, the only box with the store; queries in
    `bench/169/step1-queries.sql`, results 169 section 1):

    | arm | n | prompt | cached | uncached | cached_frac | ttft_ms mean | max |
    |---|---|---|---|---|---|---|---|
    | proactive | 89 | 19,657 | 13,127 | **6,529** | **0.6625** | **5,751.4** | 14,846 |
    | his voice | 191 | 23,286 | 22,734 | 552 | 0.9744 | 812.0 | 3,817 |

    **The bid's prompt is 3,629 tokens SMALLER and takes 7.1x longer**, because
    it recomputes 6,529 tokens against his 552. The remark is deliberately put
    on his own session so it carries his prefix (`social/l4.py`'s "ONE CALL,
    ruled 2026-10-03" -- it is Tier A and not Tier B for exactly that reason),
    and 13,127 cached of 19,657 says the two prompts part company about two
    thirds of the way in, which at this engine's 3,184-token block is roughly
    two blocks. **WHY they diverge there is NOT established** and this entry
    does not guess: reading the two prompts side by side is the open item.

    Symptom, and it is the one a person reports: Ryan, 2026-10-14, "when the
    robot gets a social bid, it makes 'thinking noises' for a relatively long
    period, like 10-15s". 17 of the 89 bids land in 10.12 to 14.85 s. The mean
    of 5.748 s reads as "a bit slow" and hides that the distribution is two
    populations -- 42 of 89 under 6 s and 17 above 10.

    Check: `ttft_ms` and `cached_tokens` per run, GROUPED BY the admitting
    trigger, never pooled. The trigger is on the ledger's `turn_admitted` row
    (`runs` and `turns` have no trigger column), and `runs.gate='gates:not-voice'`
    is NOT the selector -- `gates.py:1434` sets it for every non-voice trigger,
    so it pools proactive with presence and web.

    **Three candidates this ruled OUT, each by a column rather than by
    argument**, which is the reason the entry is worth its length: Tier A busy
    at the submit (1 of 89); the first clause's hold (releases on an `event`
    325 of 325, 193 ms mean); and the D3 decision call (`latency_ms` non-null on
    6 of 116 rows, the other 110 fallbacks with no call to time). And the
    decisive general observation: **ack-to-delta equals `ttft_ms` to three
    digits on BOTH arms** (5.748 s / 5,751.4 ms; 0.811 s / 810.7 ms), so there
    is no brain-side hold in either population and the whole difference is
    prefill.

    Two instrument traps paid for here. **28 of the 89 never streamed, and all
    28 are OUR OWN receipt outages** -- 0 SILENT, 0 ABORTED, 28
    `TierUnavailable`, 27 of them on one day, 13 provably inside named receipt
    windows and 15 clustering five-in-45-minutes like the engine stops they
    were; "31 % of the robot's bids are lost" was written and withdrawn within
    the hour, and it would have been a false finding about the robot. A
    never-streamed count is split by `final_state` before it is read, because
    silence-by-design and a lost bid point in opposite directions. And **45 of
    the 89 carry no token counts at all** (52 of 191 on the voice arm), sitting
    at the overall mean rather than in a tail, so a within-arm dose-response over
    the remainder is non-monotonic and is NOT claimed: the between-arm
    comparison is the finding, and the banded slope is "consistent at the high
    end, non-monotonic in the middle, half the arm unmeasured".

    Second-order, and the reason this is a latency invariant and not only a
    sound bug: a 10 s wait on a bid that then stays silent is also a 10 s hold
    on the engine's priority queue while Ryan may be about to speak.

18. **THE GAP RYAN FEELS BETWEEN SEEING A WORD AND HEARING IT IS THE TTS
    SERVICE'S FIRST BYTE, AND NOTHING INSIDE THE BRAIN.** Measured on HIS own
    turns (results 291 part 1, gx10-1, 2026-10-29; 32 turns,
    `role='user' AND source IN ('voice','web')`, three boots named, window
    closed at 2026-10-29T15:24:00Z before gx10-2's live `chunk_size` change
    could enter it). Symptom as he states it: "I'm seeing test in the console
    a second or two sooner than I start hearing audio" — the console's chat
    panel renders from the LIVE STREAM, so his eye gets the first token and
    his ear waits out the rest of the chain. The decomposition, median / p95
    in ms, n = 29-30 replies:

    | leg | median | p95 |
    |---|---|---|
    | first streamed token → first clause complete | 76-873 (by boot) | 888-2,207 (max 2,872) |
    | first clause → the TTS request | 0.9-1.1 | 6-98 |
    | **TTS request → TTS first byte** | **581-591** | **904-1,029** |
    | TTS first byte → chunk 0 whole, and chunk 0 → the socket | 0.4 | 1.5 |
    | first frame on the socket → first audible frame (Pi) | 95-110 | 214-326 |
    | **total, first token → first audible** | **858-1,495** | **2,019-2,956** |

    Three things follow and each one retires a guess. **(a)** The TTS first
    byte is the one leg that does not move: 581.2 / 580.8 / 591.0 ms across
    three boots and four days, 55 % of the median whole, and inside results
    72's 557-595 ms, which is therefore still live. **BUT ITS KNOB IS SPENT.**
    gx10-2 took `chunk_size` 8 → 4 on the live voice on 2026-10-29
    (15:32:34.553Z to the 15:38:05Z revert, alternating per request as a
    paired control) and reverted it on two new underruns; the voice is 8 and
    stays there, and the live file is `/config/voices.json` from
    `~/.local/state/hexapod/tts-voices` on gx10-2, NOT the repo's
    `deploy/tts-qwen3-vc/voices.json`, which results 119 made a seed no
    request reads. The biggest leg's one cheap knob has had its live trial. **(b)** The first-clause wait owns the TAIL and not the
    median: its median is below the TTS leg on both boots with n ≥ 9, while its
    p95 exceeds that leg's on two boots of three and pooled (2,207.4 against
    1,029.4 ms). The tail is SHARED, not owned — of the four
    replies over 2 s in the window, two are first-clause cases (2,872 and
    2,207 ms) and two are TTS-first-byte cases (1,133 and 1,029 ms). A single
    "biggest leg" sentence that does not say *median* or *p95* is wrong about
    one of them. **(c)** Everything else is noise: brain-side, the clause to
    the request and the first byte to the frame leaving the socket together
    run a median 1.4 ms, and the Pi's start buffer
    (`turn_marks.heard.buffered_at_start_ms`) is **0.0 on 29 of 29** — "shrink
    the start buffer" is not an available lever, it is already zero. With the
    chunk knob spent too, **the first-clause floor is the only lever left**,
    and it is Ryan's line to change.

    Check, in one pass and with no cross-box arithmetic: join `turn_marks`
    (`marks_ms.first_delta`, `first_clause`, `first_audio`, `first_heard`, all
    ms from `anchor_ts`), `tts_trace` (`clauses[0].t_request_ms`,
    `t_engine_first_byte_ms`, `t_first_chunk_ms` and `chunks[0]`'s
    `t_sent_to_pi_ms`, all ms from `t0_ts`) and `body.speaker` on `run_id`.
    `bench/291/legs.py` is the tool. Every stamp above is on the BRAIN's
    clock — `first_heard` is the body's report already converted by
    `session.py:_heard_block` — so no host skew enters; `body.speaker.frame_ts`
    is the Pi's clock and is never differenced. **A table built this way is
    tagged per `brain_started` boot and never pooled across boots**, and its
    window is closed against any live TTS change running on gx10-2, because
    the TTS-first-byte leg is exactly what `chunk_size` moves.

    The floor behind leg 1 is read from the LIVE CHILD's environ and resolved
    by driving `PacingConfig.from_env`, never by re-doing the arithmetic:
    `BRAIN_FIRST_CLAUSE_MIN_S=2.0` → `first_clause_min_chars` **37** (results
    29's affine fit inverted at its p5 lower bound); 1.5 s → 29, 1.0 s → 21.
    `bench/291/first_clause_floor.py`.
    **Since 2026-11-28 04:37Z the live value is 0** (no floor; Ryan, decision 271,
    after one filmed turn waited 0.94 s on a 17-character opener); it had been 1.0
    (21 characters) before that, not the 2.0 this entry was written under. And the
    reading of 2026-11-27 that the first clause waited 245 to 445 ms for the Pi's
    socket was WRONG: the socket attaches about 8 ms after the first delta; that
    gap was between the runs STREAMING row and the first delta.

19. **THE BENCH AND THE ROBOT DISAGREE AT THE TAIL OF THE TTS FIRST BYTE BY
    427 ms, AND THE DIFFERENCE IS NOT GPU CONTENTION — IT IS TWO DIFFERENT
    QUANTITIES, A POPULATION THAT CONTAINS ITS OWN CONTROL, AND n=30.**
    Results 291 put the service-side first chunk at p50 560.8 / p95 602.3 ms
    over 639 live clauses and the brain-side L3 at p50 583.2 / p95 1,029.4 ms
    over 30 of Ryan's turns, and the 427 ms gap was read as something that
    overlaps real turns only. Results 299 split those same 30 turns by what
    ran on gx10-2 during each TTS first-chunk window and **no named overlap
    carries it**: a Granite second pass ENDED inside the window on **0 of 30**
    (its nearest completion is before the TTS accept on 27 of 30, median
    −2.2 s — the second pass is structurally upstream of the reply), the
    decision service overlapped 2 of 30 and both sit at the median, and Tier B
    overlapped 1–2 of 30 depending on which instrument is asked. What the gap
    is instead: **(a)** 291 compared a brain-side three-hop quantity to a
    service-side one-hop one — on the same 30 turns the service's own first
    chunk is p95 966.1 ms, so 62 ms at p95, and **544.6 ms of the worst turn's
    1,133.3 ms**, was never inside the service; **(b)** the 639 clauses are not
    a control that excludes his turns, they CONTAIN all 30, and the 609 that
    are not his reach 1,840.6 ms, higher than anything he was served;
    **(c)** n=30 at p95 is one and a half observations — his p95 interpolates
    between his second and third slowest clause — and as a rate the difference
    is 4/30 against 28/609, Fisher two-sided p = 0.057. Two real mechanisms did
    show, each at n=1: the service holds its lock for a WHOLE synthesis, so a
    turn that starts while the robot is still speaking waits for the remainder
    (410.1 ms once; `lock_wait_ms` exceeds 10 ms on 4 of 752 requests but its
    maximum is 1,031.2 ms), and chunk-0 decode reached 823.2 and 701.7 ms on
    the two turns with a Tier B completion adjacent to the window (6 of 639
    clauses exceed 600 ms). Check: join the CSV's turns to the service's
    `tts.accepted` by stamp and `chars` — **never by `first_chunk_bytes`,
    which is the brain's first HTTP read (14,474) and not the service's
    `pcm_bytes` (30,720), and matches 6 of 30** — then read `L3 −
    since_accept_ms`, in which any host offset cancels because both stamps are
    the brain's. `bench/299/overlap_read.py` and `bench/299/splits.py`.
    Two instrument notes that produced wrong numbers on the way: `idx` in
    `tts.chunk` resets to 0 per SENTENCE, so counting `idx=0` lines gives 644
    where counting requests gives 639; and the 1 Hz record's `tierb_running`
    reads 0 through a Tier B request that the journal shows completing inside
    the window, because a sub-second request between two samples is invisible
    to it — **its zeros are not absences at this timescale**. The streaming
    STT (`stt-nemo-speech.service`) emits no per-request line at all, so its
    overlap is UNOBSERVABLE rather than absent, and `gpu_util_pct` is 94–96 in
    all 30 windows because the TTS decode is what saturates the GPU: neither
    can answer this question today.

20. **CUTTING THE FIRST-CLAUSE FLOOR MOVES THE FIRST-CLAUSE LEG AND NOTHING
    ELSE, AND THE WHOLE TEXT-TO-AUDIO GAP FALLS BY THE TAIL, NOT BY THE
    MEDIAN.** Decision 116 took `BRAIN_FIRST_CLAUSE_MIN_S` from 2.0 to 1.0,
    which `PacingConfig.from_env` resolves from **37 to 21 characters**; in
    force at the 2026-10-29T17:50:44Z restart (brain child 3966080). Measured
    on HIS turns either side, with `chunk_size` 8 on both sides so the TTS leg
    has no knob change (results 291 step 4, gx10-1; the before column cut like
    the after one, n=24 before / n=10 after on the legs, n=23 / n=9 on the
    total):

    | leg | before med/p95 | after med/p95 |
    |---|---|---|
    | first token → first clause complete | 306.6 / 2,207.4 | **114.8 / 319.2** |
    | **TTS request → TTS first byte** | **588.0** / 1,029.4 | **586.5** / 810.9 |
    | first frame → first audible frame | 99.4 / 260.9 | 103.5 / 327.5 |
    | **total, first token → first audible** | **1,073.3 / 2,955.5** | **914.4 / 1,261.1** |

    **The TTS leg is flat to 1.5 ms at the median across the cut, which is the
    control that makes the rest readable**: a move in it would have been an
    instrument fault, not a result (invariant 18's leg has no knob change
    here). The first-clause leg's median falls 191.8 ms and its worst single
    reply goes from 2,872.1 ms to 319.2 ms. The mechanism is mechanical and
    not inferred: **7 of the 10 clean after-openers are 21-36 characters, a
    length that could not have satisfied the old 37-character floor at all**,
    and the `boundary` clause class — which paid a median 395.9 ms waiting
    under 2.0 s — pays a median 0.1 ms under 1.0 s, while `head_end`, the
    expensive class at a median 873.0 ms and a 2,872.1 ms max, has one
    instance left at 319.2 ms.

    **Three cautions travel with these numbers or they are misread.** (a) n=10
    against n=24, sequential and with NO interleaved control, because the knob
    is global — CLAUDE.md's n-under-40 rule applies and this is a FIRST PARTIAL
    read, not the day's. (b) **At n=10 the p95 estimator returns the
    maximum**, so the after p95 column is a max-of-10; the first-clause tail
    collapse survives that reading and the single-row moves in the other legs
    do not. (c) The underrun risk results 29 sized the old floor to avoid is
    **not settled**: `body.speaker.underruns` run 23 over 24 replies before
    and 13 over 10 after (max 8 → 6), nominally up per reply and down at the
    max, which at these n is not a difference and not a clean bill either.

    Two population traps this read found, both of which make a before/after
    table lie if they are skipped. **A phantom turn has no text-to-audio lag
    at all** — the 2026-10-29T18:40:25.984Z row (results 301) was invented by
    the second pass over 2.944 s of silence, and it donated an L1 of 0.0 ms to
    an unfiltered median. **And the exclusion test may not exist on the before
    side**: `second_pass_clip_s` / `second_pass_lead_s` are task 297's
    instruments, first written at 2026-10-29T15:30:14.415Z, so 0 of 454
    before-window STT rows carry them — ABSENT, not clean. The older
    `second_pass_truncated` IS testable both sides and found **6 of 28** of the
    before turns on a truncated clip, which is why the before column is re-cut
    rather than quoted. Join his turns to their STT `turn_marks` row by that
    row's own `final` stamp (`anchor_ts` + `marks_ms.final`), print the matched
    count first, and drive the join on a window with a known positive.

21. **THE BRAIN'S TTS CLIENT REOPENS TCP ON ALMOST EVERY TURN, AND IT COSTS
    SINGLE-DIGIT MILLISECONDS — SO A COLD CONNECTION IS NOT A LATENCY
    EXPLANATION ON THIS LAN.** Task 307, 2026-10-29, gx10-1. `httpx 0.28.1`'s
    `Limits` default is `keepalive_expiry=5.0` and
    `Qwen3TtsEngine._http` passes no `limits=`, so the pooled connection to the
    speech engine expires **5 s** after a reply ends — between two clauses of
    one reply, not only at a conversation block's first clause. Measured on
    results 299's own 30 turns, re-cut on that 5 s bound: **28 of 30 were cold
    and 23 of those spent ≤ 8.5 ms outside the service**, while the 2 turns
    that were genuinely warm read 5.0 and 5.5 ms — inside the cold cluster.
    `connect_tcp` itself is **p50 0.249 ms** on loopback, cold minus warm
    **0.404 ms** at n=25 (`bench/307/connection_probe.json` arm B), and one
    turn after a 1,602.6 s silence cost **2.7 ms** outside the service.

    **Three traps this invariant exists to stop.** (a) **A `first`/`later`
    split on a 300 s conversation boundary is not a split on connection
    state**: results 299's `first n=11 p95 341.4` reproduces to the decimal
    only when the 300 s gap is taken against HIS OWN TURNS; against every
    request the client actually made it is `n=4 p95 122.4` against
    `n=26 p95 120.6` and the maximum moves to `later`. Classify by the pool of
    requests the CLIENT made — each later clause of a reply and the robot's
    unprompted speech warm the socket too — and census that pool for holes
    first (307 section 3.2: 0 of 135 spoken assistant turns without a
    `tts_trace` row). (b) **`keepalive_expiry=None` on the client fixes
    nothing**, because the SERVER closes the idle connection as well: the TTS
    wrapper's `uvicorn.run(app, host=…, port=…)` passes no
    `timeout_keep_alive`, whose default is 5, and real uvicorn 0.52.4 driven
    with real defaults against a client told never to expire **reconnected
    after a 6 s idle** (arm C). A keepalive worth building is a poll under
    5 s — ~21,600 requests a day for 0.4 ms, refused in 307 section 5.
    (c) **Nothing on a `tts_trace` clause row could split connect from request
    before this landing**; the four ARRIVING stamps `t_connect_start_ms`,
    `t_connect_done_ms`, `t_send_headers_ms`, `t_response_headers_ms` do, their
    baseline is their ABSENCE on all 137 earlier rows, and the piece they are
    there to settle is `t_engine_first_byte_ms − t_response_headers_ms` — the
    brain's own read AFTER the service has answered, the one candidate left for
    299's 544.6 ms turn.

22. **A VIEW HOOK ON EVERY STATE WRITE RUNS ON WHOEVER WROTE, AND ITS COST IS
    THE TABLE'S, NOT THE ROW'S.** Brief 393, 2026-11-07, gx10-1, read-only
    (no profiler attaches there: `ptrace_scope` 1, `perf_event_paranoid` 4).
    The brain's main thread sat at **44-46% CPU** with the room empty, 48
    context switches a second (work, not a poll), and **read 1,131 MB through
    276,236 `read(2)`s of 4 KiB in 10 s** (`/proc/<pid>/task/<tid>/io`) -- SQLite
    pages. `RenderedViews.on_write` renders SELF.md, ROOM.md and the mind views
    after every `state` write (0.5 s debounce), on the writer's thread, and
    `state.body_pose` is written about five times a second from the body
    server ON THE LOOP: ROOM.md was rewritten **19 times in 10 s**. One render,
    timed on the live file through `Store.open_read_only`: **197 ms of CPU and
    54 MB**, 189 ms of it `scan_entities`' object read, `kind = 'object' ORDER
    BY last_seen DESC LIMIT 64` with only an index on `kind` -- a sort of
    **216,899** rows to keep 64 (the scan's own comment sized it on 246).
    Every store-socket call perception makes waits behind it: that is 391's
    pose read, p95 179-189 ms every minute, max 647 ms, and 1 target in 5 late.
    `LiveBlockSource` runs the same scan once per turn. Migration 0022
    (`entities (kind, last_seen)`) makes it 215.28 -> 0.12 ms on a copy of the
    table (`bench/393/entities_index.py`). **The check:** a table that grows
    without bound behind an `ORDER BY ... LIMIT` read is an `EXPLAIN QUERY
    PLAN` with `USE TEMP B-TREE` in it; read the plan of the SQL the reader
    actually sends (`tests/rules/test_393_the_roster_read_is_a_range_read.py`
    captures it off the store's connection), and read the table's row count
    against the number the code's comment assumed.

    AND INVARIANT 16's SHAPE AT SHUTDOWN (2026-11-07): `roonapi` 0.1.6's
    `RoonApi.stop()` -> `websocket-client` 1.9.2 `WebSocket.close(timeout=3)`
    waits for a close frame its own `run_forever` thread reads first, so it
    waits the whole 3 s -- measured **3.004 s** against the live core, **0.000
    s** with `timeout=0` (`bench/393/roon_close_wait.py`) -- synchronously, on
    the loop, inside `Brain.stop`. It was the outgoing child's "shutdown did
    not finish inside its 3.0 s budget; last step 'stop'" at 54 restarts from
    2026-10-29 03:23Z, present exactly when the child had opened a Roon client.
    A stop of 3.077 or 3.252 s is the tell: a cancelled await always reads
    3.00x, a blocking call overruns.

23. **A REQUEST CANCELLED TWICE, THE SECOND INSIDE HTTPCORE'S CLOSE OF THE
    FIRST, HOLDS ITS CONNECTION FOR EVER.** Brief 891, 2026-12-06
    02:42:20-03:29:53Z, gx10-1 `brain.log.3.gz`: 405 `PoolTimeout` lines,
    every Tier B consumer (`deadline of 4.0 s passed (PoolTimeout)` on the
    judgement first), the engine idle, every gateway slot free. httpx 0.28.1
    / httpcore 1.0.9 close a cancelled request in an `except` shielded only
    against anyio's own scopes; a native `Task.cancel` one loop tick later
    interrupts that close and the connection stays `ACTIVE` with no request.
    His turn cancels a call twice (the abort, then the consumer's own cancel
    reaching it through its awaiter); eight such and the pool is gone. **The
    check:** `/health.gateway.pool_b` (and `pool`): `conn_in_use` above
    `in_use` with nothing in flight is the wedge; `reaped` counts the
    connections the gateway closed for it. A cancel that reaches an httpx
    call goes through `pool.cancel_once` / `pool.guarded`, and a stream
    closes through `pool.closed`
    (`tests/contract/test_891_a_cancelled_call_cannot_hold_a_connection.py`).

24. **A ROW THAT NO LONGER STANDS IS OFF THE TURN: NOT RETURNED, NOT WALKED.**
    Brief 940, 2026-12-11, decision 393. Rows are marked, never deleted
    (a retracted or superseded fact, a retired question, a dropped ask, a
    retracted finding), so every reader that filters them in Python after
    the read pays for the whole history, and a top-k cut taken before the
    filter lets a dead row take a standing one's place. Fixed: the warm
    memory builds no item for a fact out of force or an ask dropped or
    merged (nothing in the matrix a turn's search multiplies, nothing
    embedded or kept); `recall_memory`'s fact leg reads `row_status =
    'open'` beside the key range, one SEARCH of `state_curiosity_status`;
    `pages.all_pages` reads a key range, not `LIKE`; a retracted question or
    finding resolves to no line. **The check:** seed ten thousand dead rows
    beside one standing and count the rows the reader is handed
    (`tests/rules/test_940_...`); `bench/940/census.py` and
    `bench/940/turn_reads.py` read the live counts and medians mode=ro.
    STILL WALKED, each larger than 940: quick recall's turn matrix and vec0
    over superseded turns' vectors, and `ledger_recall_fts` over the
    `remember_fact` rows of withdrawn facts (both append-only, filtered
    after the top k); the aggregate rows read whole per turn (`mind.goals`
    with its archive, `mind.asked`, `mind.taste`, a page's refused and
    retracted links), a table split.

25. **THE RAISED TASTE IS MATCHED IN PROCESS: NO ENGINE CALL FOR THE MATCH,
    AND THE MATCH WITH ITS EMBED IS UNDER 5 MS AT P99.** Brief 949, design
    3.3 (1). His utterance (the short ones quick recall skips included) is
    embedded once, without the query prefix (as the occasions are), by the
    gateway's own bge-small `encode` and put to the
    standing tastes' occasion vectors held warm (`brain.context.
    raised_taste.TasteVectors`, one matrix product); the nearest over
    `mind.taste_raised.NEAR_FLOOR` is the raised taste, one at most. The
    match takes an `encode` callable and nothing else: no gateway, no Tier A
    or Tier B request, no store read (the keeper reads `mind.taste` and the
    turns that drew each occasion off the turn). **ONE EMBED PER TURN, AND A
    LONG ONE IS NOT INSIDE 5 MS ON THIS CPU:** measured on gx10-2 (bge-small,
    2 threads, 12-12, `encode` alone): 2.6 to 3.7 ms at the median for 7 to
    20 characters (p98 under 3.8), 4.0 to 5.1 ms for 40 to 70 (p98 to 5.6),
    and the query prefix adds 1.5 to 1.8 ms to either, so the match does not
    use quick recall's query vector. A turn of 24 characters or more takes
    the vector of the engine's own row embed of his turn (`_embed_row` ->
    `recall.embed_turn`: the same words, no prefix, spawned at his commit,
    already paid on every turn) and embeds nothing; a shorter turn is
    embedded for the match. **The check:**
    `tests/rules/test_949_the_match_is_in_process_and_fast.py` times
    embed-plus-match over his kinds of utterance on the real embedder
    against a warm matrix at the live taste count, p99 under 5 ms, and runs
    the match beside a gateway whose every engine method raises. A path that
    needs a Tier B judgement to pick the taste is not this rule's: the
    appraisal after the reply may only refuse the code's choice.

## Migration checklist for a new model or engine

Written for the Qwen4.0-Next-Flash migration Ryan expects and for any
swap before it. Each item is an invariant above that a swap has broken
once already, in the order a swap meets them.

1. The checkpoint's layout before any boot: `config.json`'s quant
   method and groups, the safetensors index for the PLE (n-gram) table's
   files, dtypes and scales, and whether the target runtime's loader
   accepts that layout (results 58 Part B: both of our runtimes refused
   an in-shard NVFP4 PLE table at named lines; the publisher's own
   runtime was the one that loaded it). A refusal is the runtime's, not
   the checkpoint's, and the model card's discussions may name the
   runtime that works.
2. Tokenizer and chat template compared by hash with the previous
   checkpoint's (results 55 read 2: identical across all four
   checkpoints of one family; a difference changes the seal and every
   count).
3. The new engine's argv as the diff from the previous engine's LIVE
   argv, every dropped flag named (invariant 5); the bind on loopback
   for the API and for vLLM's internal sockets under host networking
   (`VLLM_HOST_IP`, `GLOO_SOCKET_IFNAME`; results 58 D8: 22 listeners on
   the public IPv6 without them).
4. The engine's start lines read before the brain is touched: the
   attention block (invariant 1), the KV pool and concurrency, the
   listeners, the restart policy proved by read-back from a detached
   job in its own cgroup (CLAUDE.md).
5. The brain's pins re-resolved at the swap: `BRAIN_PREFIX_BLOCK` to
   the printed block, `BRAIN_HISTORY_MAX_BLOCKS` to the same token span,
   the model lock to the served model and revision (item 34).
   **`BRAIN_PREFIX_BLOCK` is REQUIRED (2026-09-25) and a swap that
   forgets it is a brain that will not start** -- by design: the four-
   source fallback that used to cover a forgotten pin resolved
   `block_size="4"` off this engine's `/metrics` and mis-aligned every
   prompt with nothing in the log to say so (invariant 1). Take the
   number from the new engine's own serve line, confirm it against the
   GCD of a day's non-zero `cached_tokens` before trusting it, and set
   it in BOTH `~/.config/hexapod/brain.env` and
   `deploy/brain.env.example` -- the template is the fresh-box path and
   it is now the only place a new box gets the value.
6. MTP off until the withheld block is handled (invariant 2); the
   multimodal cache off unless frames can repeat (invariant 6).
7. The first warm's `cached_tokens` at the floor (invariants 3, 4),
   and the clause constants refitted on `reason='audio_end'` rows once
   the new voice has produced about 800 clause-0 rows (invariant 8).
8. The frozen conversation suite (task 60's protocol, task 69's
   manifest shape) run once under a producer hold as the new baseline,
   then Ryan's turns read per leg against results 69 and results 56
   column A. His judgement of coherence decides the model; the suite
   decides the latency and the regressions.
9. A memory watch for the first hours (task 68's sampler shape:
   per-process RssAnon, the cgroup's `anon` against `file`, driver
   memory, the request counters) before any long bench.
10. **The runtime's PROVENANCE, not its version string, and met before
   item 3.** A checkpoint that will not start is not evidence about the
   engine's version until the same version has been tried as a
   different artefact. On this box the same nominal vLLM 0.28.0 is two
   different things, and one of them cannot load a checkpoint the other
   serves (results 101 A.2):

   | vLLM 0.28.0 or equivalent | outcome on the 35B-A3B |
   |---|---|
   | pip/uv **wheel** in a venv (`/home/ryan/venvs/vllm`, 2026-09-06) | 12 loads, 12 killed in `profile_run` |
   | **source build** in a container (`8e685d198`, image 2026-08-26) | serves, no patches, no PLE offload |
   | upstream's **official image** `vllm/vllm-openai:v0.28.0` | serves on a GB10 at TP1, per vLLM's own recipe page |
   | that official image **on this box** | UNTRIED, and it is the row that discriminates |

   Twelve failures were read as "the build is the difference" and the
   next step was a bisect from `8e685d198` down to 0.28.0; the recipe
   page's own GB10 measurement (6,265 prefill / 97.7 decode tok/s on
   0.28.0 from that image) makes the version number the wrong axis and
   the bisect was struck. So: before concluding anything about a
   version, try that version as the publisher shipped it.

   The same read establishes that no released vLLM fixes this signature,
   which a migration should not expect to solve by upgrading. The four
   upstream items, by number, so a later reader can check their state
   rather than trust this line:

   * **PR #49760** — our exact failure in upstream's words ("the startup
     profiling transient can ... hard-wedge the entire host"), for
     integrated/unified-memory GPUs. Adds
     `VLLM_UNIFIED_MEMORY_HOST_RESERVE_GB` (default 8) and an allocator
     cap before `profile_run`. OPEN, needs-rebase, in no release. It is
     a fail-clean **guard, not a cure** — our watchdog already fills that
     role and fires earlier — and being unmerged it cannot explain why
     the source build serves.
   * **Issue #55569** — GB10, open. Allocator fragmentation from
     ever-changing buffer sizes, not peak size;
     `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` fixes it
     generically. Never set in any of our twelve loads, and `profile_run`
     does exactly the varying-size churn it blames. Untested here.
   * **Issue #56830** — open at 0.29.0. On integrated GPUs the startup
     profiler substitutes system-wide `psutil.virtual_memory().available`
     for device metrics. **This is why a unified-memory load failure is
     host-side with the GPU flat**, which is an instrument caveat as much
     as a bug: do not read a flat GPU as "the GPU was not involved".
   * **Issue #41619** — closed, not planned, and does NOT apply: it fails
     in `_allocate_kv_cache_tensors()` after `determine_available_memory`
     returns, whereas these loads died inside `profile_run` before any
     mamba state existed. Kept here because the model family matches and
     it will be found by anyone searching this signature.

   **RESOLVED 2026-09-25, and the answer is a package, not a version.**
   Arm 1 served the 35B in upstream's own `vllm/vllm-openai:v0.28.0`, so the
   version was never the blocker. Arm 2 then served it **in the failing venv's
   own configuration** with two packages added: `flashinfer-cubin` and
   `flashinfer-jit-cache`. Without them FlashInfer **JIT-compiles its kernels
   at runtime** — host-side `nvcc`/`ptxas` and LLVM — inside the profiling
   forward pass, which is where all twelve loads died: host memory collapsing
   with the GPU flat, 68–99 GiB in twenty seconds, invariant to every flag,
   because no serving flag turns kernel compilation off.

   > **A venv install of vLLM on a GB10 must carry `flashinfer-cubin` and
   > `flashinfer-jit-cache`, or it compiles kernels in host memory inside
   > `profile_run` and the load dies with the GPU idle.** The container images
   > ship them (6.7 GB of them); a `pip`/`uv` install of `vllm` does not pull
   > them, and `flashinfer-cubin` is not on PyPI. Check with
   > `python -c "import importlib.util as u; print(bool(u.find_spec('flashinfer_cubin')))"`
   > before blaming the model, the flags or the memory.

   Nine load windows eliminated free headroom, active parameters,
   architecture, compile cache, image count, modality, `--max-model-len`, the
   multimodal encoder, `--max-num-batched-tokens`, the Mamba cache mode and
   the worker start method — every one correctly, because none of them was it.
   The thing itself was not reachable by any flag and was never going to be.

   On unified memory `--gpu-memory-utilization` bounds the resident
   server, **not the load** (results 99; PR #49760's premise says the
   same). Ours was 0.30 to 0.35, at or below the recipe's 0.5 cap for
   Spark, so a load that exhausts the pool is not answered by lowering
   it.

## Instrument caveats that have produced false readings

- **A flat GPU during a unified-memory load failure does not mean the GPU
  was uninvolved.** On integrated GPUs vLLM's startup profiler measures the
  HOST pool through `psutil.virtual_memory().available`, not device metrics
  (vLLM issue #56830, open at 0.29.0), so a `profile_run` that exhausts the
  pool shows as host `MemAvailable` collapsing with the GPU unmoved. Twelve
  loads on this box read that way (results 101 A.2, results 99 Parts G-L).
- `runs` is a transition log: an orphan is the LATEST state per run_id,
  never a count of PENDING or STREAMING rows (results 68).
- **`runs.error` is the exception's one LINE and holds no frames.** A
  traceback quoted in a report is a reconstruction from a live session
  unless it is re-resolved line by line against the tree; nothing in the
  store keeps one (results 111 §9.1, where the seven frames are labelled
  a reconstruction and each is re-resolved).
- **An abort burst and a dropped client connection are the SAME SHAPE in
  `runs`**: a cluster of `ABORTED` as the latest state per `run_id`, in
  the same seconds, with no error text. Only `ledger`'s
  `run_aborted` `reason` key separates them (`superseded-merge` and
  `barge_in` are a person talking fast into a robot that is already
  speaking). A deploy or restart that lands next to a live conversation
  reads that field before reporting either way -- and an abort *rate per
  day* is not evidence, because the denominator is how much was said and
  `runs` does not carry it (results 111 §9.9, where exactly this reading
  was made and retracted; those rows also carry `heard_text`, which is
  Ryan's words, and is never selected).
- The engine's `Prefix cache hit rate` line is a windowed aggregate
  over all consumers; it cannot answer a per-request or per-population
  question (results 55).
- Aborted requests (the first-clause request) return no usage block:
  `cached_tokens` NULL is unknown, not zero; take the uncached count
  from the completed sibling (results 55 D7).
- Perception's SEV clip describes go over raw http.client and write no
  ledger row unless an EVENT survives (`sev.py:1311-1325`, `:2565-2570`);
  the engine's request log is their only witness (results 68).
- `hold_release='cap'` is initialised before the loop (`engine.py:3096`)
  and is false on about half the rows that carry it (results 69).
- `chain.eos_to_first_heard_ms` is attach-anchored under an eos label;
  `marks_ms.eos` is NULL on every row; do not use it until fixed
  (results 69).
- `request1_max_tokens` reads 512 whenever tools are offered
  (`engine.py:3044`); the abort is the only ceiling (results 69).
- `TAIL_BUDGET_TOKENS` is a word count (no `count_tokens` on the
  assembler, `app.py:1433-1453`), not the engine's token count (task 70).
  **2026-12-11 (962):** `fit_tail` cut a protected block by words from its
  END, so a social frame whose choice is its last line (921) lost it: 39 of
  54 frames from 12-10 ~17:17Z, withheld as `unchosen`. The directive slot is
  now cut by whole units (`blocks.cut_units`, `l4.frame_units`), the choice
  kept last; `turn_request.choice_present` says whether it rode.
  **962b:** 962 ranked the frame's want as droppable because the engine puts
  the remark's note ahead of the frame (`note_in_instruction_position`), and
  every post-962 frame lost its point. The floor is now what stands ahead,
  the urge with its point, and the choice (about 350 tokens on a typical
  item); `item_present` and `frame_dropped` are on the row.
  **2026-12-11 (963):** a turn that answers nobody (the `social` trigger: a
  remark, its retry, an afterthought) fits its tail to
  `REMARK_TAIL_BUDGET_TOKENS` = 800 (`blocks.py`, passed by the assembler as
  `remark=True`); his turns keep 500. About 140 ms more on a remark's own
  first token (300 uncached tokens at the 0.4715 ms/token baseline above);
  nobody waits on it and his onset still aborts it (decision 216).
- A bench row is kept only when the engine's queue, prefill and
  inference counters each moved by exactly 1 in its window; a decode or
  brain-path row beside production describes is reported load-annotated
  with its in-window request count (results 56, 69).
- The engine's throughput log line carries two figures; a greedy
  pattern captures the second (generation) one (results 68).
- The memory quantity that sees harm is `buff/cache` and the loader's
  `ms/op`, and for a container the cgroup's `anon`; `MemAvailable`
  counts reclaimable cache (CLAUDE.md).
- A derived column aliased back onto the name it came from reorders the
  answer silently: `SELECT substr(ts,12,12) AS ts ... ORDER BY ts DESC`
  makes SQLite sort by the ALIAS, i.e. time-of-day across every day, and
  it showed yesterday's rows as the newest (task 70, 2026-09-23).
- An `HH:MM:SS` window over a container's log matches every day in it:
  `docker logs` on an engine that has run three days answered a
  twenty-minute question with three days of rows, and the describe count
  came out an order of magnitude high (task 68, 2026-09-23). Anchor the
  filter on the full timestamp.
- `LIKE '%error%'` matches the KEY: 45 perception rows counted as errors
  were rows holding `"error": null` (results 68).
- No PSI file and no load average sees the GPU taking the DRAM
  bandwidth on this box, and `/proc/pressure/memory` and
  `/proc/pressure/io` read 0.00 with every reclaim counter at zero
  through it; the instruments that move are a pre-faulted 16 MB memcpy
  and `nvidia-smi power.draw`, and `utilization.gpu` alone does not
  discriminate (invariant 12, task 97 Part C).
- A CPU timing number from gx10-1 that does not name its cores is two
  numbers 1.89x apart (invariant 13).
- `eos_to_first_heard_ms` on the REPLY row is anchored on `attach`, not on
  `speech_end`, so it is not the end-of-utterance → first-sound leg and
  understates it by ~1.4 s. `marks.py`'s `_ANCHOR_ORDER` takes the first
  ordered mark present and `first_heard` is excluded from candidacy outright
  (`marks.py:324-332`, the task 95 fix); on a reply row the ordered mark that
  wins is `attach`, and the eos lives on the SEPARATE mic-side row
  (`reason='final'`, `anchor='speech_end'`, `run_id` NULL). **Nothing computes
  the true leg today.** It has to be assembled across the `speech_end_key`
  join (task 95 B.5) as
  `(reply anchor_ts + eos_to_first_heard_ms) - (mic anchor_ts)`.
  Measured 2026-09-25 on gx10-1: **2,813 ms and 2,858 ms true against 1,381.3
  and 1,459.6 attach-anchored**, the difference being 1,432 and 1,398 ms of
  commit + admit + build between the two anchors (results 108 Part C §C.1.5).
  A first-sound number quoted without its ANCHOR is the stopwatch-naming rule
  again: name what it stops on, and name what it starts on.
  The same read confirmed the task 95 Part A negative regression
  (`playback.py:436-441`, 300 of 303 rows negative for six days) is **not**
  recurring: six values, all positive — 1,053.5, 1,381.3, 1,459.6, 1,632.1,
  1,333.5 and 3,682.0 ms.

## Where to look first when a turn is slow

**Before any of it: establish that the turn was slow and not DEAD.** A turn
that produced no words at all leaves no `ttft_ms`, no `uncached` and no leg
to time, so every instrument below reads as absence rather than as a fault,
and the transcript reads as silence. The latest state per `run_id` being
`ERROR` with the exception in `runs.error` costs one query and settles it
(invariant 15, which has the query and two more symptoms). Six of six turns
read that way on 2026-09-28 and the robot was silent in front of Ryan for
15 m 31 s.

1. The warm's last ten rows: `prompt_tokens`, `cached_tokens`,
   `uncached`, `ttft_ms`. Uncached 17 at 220 to 460 ms is healthy on
   the 2026-09-23 engine. A constant large uncached is invariant 1 or
   3; one block exactly is invariant 2; growing over passes is
   invariant 4.
2. The engine's start lines: the block, the KV pool, the argv against
   the previous engine's identity file (invariants 1, 5).
3. Ryan's turns, request 1 and request 2 apart, with the tail
   (prompt − seal) and the `Running`/`Waiting` gauges nearest each; a
   turn with `Waiting 0` beside a warm's 12,000-token prefill is a
   collision, not the engine (results 55 D7, task 57 C).
4. `VLLM::EngineCore` RssAnon against the request log's describes
   (invariant 6) and the watchdog's own log.
5. The per-leg table against results 69 and results 56 column A.
