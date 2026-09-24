# Turn latency as an architecture

Draft for Ryan and the next planning session. Written 2026-09-24 by a
design subagent of the planning session from the results files named
beside each number; reviewed and placed by the planning session. Status
of every number is marked: **[measured]** means it is in a
`docs/results/` file (or a bench file named here) with its query;
**[inferred]** means it is arithmetic on measured numbers, or a reading
from code, and has not itself been measured; **[proposal]** means a
design idea. A number with no citation does not appear in this file.
Where a term has never been measured, it says so.

Two spans are covered. The first runs from the moment Ryan stops talking
to the robot's first audible sound. The second runs from his first word
of an interruption to the robot falling silent.

Two facts that shape everything below:

- The kept language engine is `qwen3.8-flash-next` on gx10-1 (results 69
  B.1). Speech (STT and TTS) and Tier B run on gx10-2, so the language
  model's decode no longer competes with the voice for a GPU
  (REWRITE-PLAN §3, task 19).
- No instrument today measures the whole first span end to end on this
  engine. Results 69 B.1 marks eos→first heard "NOT PRODUCED", and the
  ledger field named `eos_to_first_heard_ms` is anchored on whatever
  mark the turn happened to have, never on eos (results 69 "Also
  recorded" 2: `marks_ms.eos` NULL on all 9,896 rows). The budget below
  is therefore a sum of legs, each measured separately, and the sum is
  marked inferred.

---

## 1. The chain, in one picture

```
Ryan stops talking
  │ (1) the brain waits for silence            0.352 s live until 2026-09-24; 0.512 s since   CONSTANT (a trade)
  │ (2) commit → STT final                     0.041 s                                        ENGINE
  │ (3) final → request 1 sent                 unmeasured as a leg                            ARCHITECTURE
  │ (4) request 1 time to first token          ~0.47 s at the median uncached count            ENGINE (238 ms) + ARCH (the tail)
  │ (5) first token → first clause cut         0.645 s median on Ryan's turns                  CONSTANT (the 37-char floor) + ENGINE (25.5 tok/s)
  │ (6) clause → TTS first byte                0.56-0.59 s                                     ENGINE (78 % chunk-0 decode); chunk_size is a trade
  │ (7) the engine's silent head               0.45-1.1 s per clause, live onsets p50 0.61 s   ENGINE (the model's own); a handle exists (trim) and is off
  │ (8) link + Pi prefill + playback start     ~0.08 s known; playback start unmeasured        ARCHITECTURE
  ▼
first audible sound            ≈ 2.9-3.0 s if the medians simply add          [inferred]

Ryan starts talking over the robot
  │ (a) the barge decision                     "the 0.5 s decision gate" (0.4 s speech run or 3 words)   CONSTANT (a trade)
  │ (b) the cancel frame reaches the socket    0 to 1.087 s before the fix (a full 64 KiB write buffer)   ARCHITECTURE, now bounded
  │ (c) the cancel is queued behind PCM        up to ~11 s before the fix; now ≤ 2.02 s in the link       ARCHITECTURE, fixed 2026-09-24
  │ (d) the Pi reads it and clears             instant drop; device latency unmeasured                     BODY
  ▼
robot silent                   before the fix: 0.5 s + a tail reaching seconds on ~10 % of barges [measured]
                               after the fix: ≈ the decision gate + tens of ms                    [inferred, unverified]
```

---

## 2. Budget: end of Ryan's speech to the robot's first sound

### 2.1 The table

| # | Term | Value | Status | Source | Kind |
|---|---|---|---|---|---|
| 1 | Silence wait before the turn is committed | **352 ms** p50, p90 352, max 2,368 (n 312); 31 of 316 turns still voiced after the commit (9.8 %) | measured | `bench/83/gx10-1/in-flight.md` §5 (`eos_to_commit_ms` on `turn_marks`); the constant is `VAD_MIN_SILENCE_S = 0.35` at `brain/src/brain/gateway_voice/turn_end.py:80` plus one 512-sample frame | Constant, a trade |
| 1' | The same wait since 2026-09-24 | **0.5 s set, 0.512 s live** (quantised by the VAD's 512-sample window) | measured (recorded) | `docs/rules/voice-gateway.md:281-286` and the table row at `:341` | Constant, a trade |
| 2 | Commit → STT final | **41.0 ms** p50, 41.5 p90, 69.5 max; replicated 40.9 ms; WER 0 on twelve utterances | measured (gx10-2, quiet box) | results 82 B.2, B.5 | Engine property |
| 3 | Final → request 1 admitted (prompt assembly, recall) | **unmeasured as a leg**. One component is known: recall `total_ms` 33.0 on turn 7233 | measured (one component only) | results 70 A.1 (the recall row) | Architectural |
| 4 | Request 1 time to first token | **TTFT = 237.9 ms + 0.4715 ms × uncached tokens** (2,121 tok/s), fitted on three bands, held out to 0.3-1.7 % at 19k tokens | measured (producer hold, 144 strict rows) | results 69 B.1 | Engine property (the 238 ms and the rate) |
| 4' | Ryan's first request's uncached count | **p50 488** (min 307, max 3,500, n 70) → **~468 ms** on the fit; about 60 % of those tokens are ours (`## Now` 24, room+self+recall 430, his words 15, template 17) | measured | results 70 A.2, A.1 | Architectural (the ~230 ms tail is ours to move) |
| 4'' | Live request-1 rows in a conversation | 517.8 ms and 593.1 ms (`turn/1`), 498-619 ms (`turn/2`), every one cached on a 1,600 boundary after the seal fix | measured (live, not a hold) | results 70 A.3 re-seal read | — |
| 5 | First token → first clause cut | **645 ms median** on Ryan's turns | measured | results 69 Part C (quoting task 69 Part A) | Constant (the floor) + engine (decode) |
| 5' | The floor that sets it | `BRAIN_FIRST_CLAUSE_MIN_S = 2.0` converts to **37 spoken characters** through `pacing.py:545/591`; live window for clause 0 is [37, 120] since the ceiling moved 70 → 120 at 23:15Z on 2026-09-23 | measured (live environ) | results 69 B.1 note (a); results 74 L.2, L.3; results 79 §7.5 (knobs on the running process) | Constant, a trade |
| 5'' | Decode rate | **25.47 tok/s** p50 on 48 completions | measured | results 69 B.1 | Engine property |
| 6 | Clause text → TTS first byte | **557-563 ms** warm, one request in flight (A.3); **585.6 ms** p50 at `chunk_size` 8 (B.2); **580.5 ms** p50 over 54 kept rows (B.5). Split: setup ~92-111 ms (which is the chunk-0 waveform decode, results 78 A.1), prefill 28.7 ms, chunk-0 codec decode 436.9 ms = **78 %** | measured (gx10-2) | results 72 A.3, B.2, B.5; results 78 A.1 | Engine property |
| 6' | What `chunk_size` buys | 4: **354.6 ms** p50 (−226 ms) but cumulative buffer minimum **−26.5 ms** worst vs **+75.9 ms** at 8; 0/54 underruns at either size once a 50 ms prebuffer or the 200 ms sentence pause is counted | measured | results 72 B.5 | Constant, a trade (first byte vs cushion) |
| 6'' | Tier B contention on the first byte | a gist call in flight at the first synthesis costs clause 0's first byte **+814 ms p50, +2,864 ms p90** (n 12 vs 565 clear); exposure **1 reply in 48** | measured (quoted) | `docs/rules/turn-latency-invariants.md` "WHAT THE MARGIN CANNOT SEE" (task 75 Part A; results 75 does not exist as a file) | Architectural |
| 7 | The engine's silent head on every clause | stand-in: **450-900 ms, median 490** (B.7b, 10 clauses); **330-1,110 ms, median 530** (task 80 corpus, 42 clauses); live onset positions on 27 live clauses: **p50 610, p90 1,010, max 1,100 ms** | measured (stand-in: results 72/78; live: bench 80) | results 72 B.7, B.7b; results 78 "Task 80 — the head-trim corpus"; `bench/80/gx10-1/live-trim-record.md` §2 | Engine property (the model's own) |
| 7' | Its source | Not the reference clip (80 ms leading silence at −50 dBFS); not an appended silence (the 0.5 s append is dead code on the live path, which uses the precomputed `.pt`) | measured | results 85 Part A and "The appended-silence candidate is FALSIFIED" | — |
| 7'' | The brain-side head trim | **OFF** since 2026-09-23 22:52:13Z; on Ryan's report of clipped words; the report is unexplained and the retraction's two numerical reasons were withdrawn | measured (live environ) | results 74 Part K and its 2026-09-24 correction; `live-trim-record.md` §0, §8 | — |
| 8 | Head link | **1.8 ms p50, 2.4 ms p95** from the robot | measured | REWRITE-PLAN §3.2 (task 15) | Architectural |
| 8' | Pi speaker prefill | **80 ms** (`prefill_samples = 1280` at 16 kHz) | measured (read from code) | `bench/83/gx10-1/in-flight.md` §3 | Constant |
| 8'' | Pi playback start after the first PCM | **unmeasured**. Results 69 B.1 marks first_audio→first_heard NOT PRODUCED | — | results 69 B.1 | — |
| 9 | Sentence pause between clauses | `PAUSE_SENTENCE_MS = 200`, real zero PCM, no env override; since 46a72742 the measured tail is subtracted from it (mean applied 44.6 ms on sentence ends) | measured | invariants file 8b; results 74 Part J, Part M | Constant, prosody |

### 2.2 The sum, and two cross-checks

Adding the medians at the pre-2026-09-24 wait: 0.352 + 0.041 + (leg 3,
unknown, call it 0.05) + 0.47 + 0.645 + 0.58 + 0.61 + 0.08 ≈ **2.8-2.9 s**
to first sound; with the 0.512 s wait ≈ **3.0 s**. **[inferred]** A sum
of medians is not the median of the sum, and leg 3 and the Pi's
playback start are guesses.

Cross-checks, both older instruments: the old vendor engine's eos→first
heard was **2.71 s** (results 55 D7 as quoted in
`turn-latency-invariants.md` "The chain"), and Ryan's 21 turns on the
direct head link came in at **2.9 s p50** (task 15, DESIGN-SUMMARY §8).
The sum is in that range, which says the leg decomposition is not
missing a large term; it does not say the sum is right.

What is inside the sum that a listener actually waits on, by size: the
head silence (~0.6 s), the first-clause wait (~0.65 s), the TTS first
byte (~0.58 s), the silence wait (0.35 → 0.51 s), request 1's TTFT
(~0.47 s). No single term is over a quarter of the whole. **There is no
one fix.**

### 2.3 What the measurements cannot see

- The live TTS's head silence has only been measured on task 78's
  stand-in (`127.0.0.1:8014`) from stored PCM; on the live path the only
  reading is the trim's onset position, which exists for 27 clauses and
  only when the trim was on (`live-trim-record.md` §1, §5). Task 80 step
  1 (commit 51134dc2) added `onset_ms` recorded with the trim off, so a
  live population can now be gathered without cutting anything; it has
  not yet been gathered into a results file.
- The handoff reports that the silence wait is **86 percent of the
  pre-admission delay** and that the live STT share reads **~47 ms**
  (commit 5f478d74). Neither number is in a results file yet; results 82
  Part A is marked OPEN. They are quoted here as unrecorded and must be
  written into results 82 before a brief cites them.
- The margin instrument (task 71's 0 of 491) is production-side and says
  nothing about what the ear hears once the gateway runs ahead of
  realtime (results 74 Part A).

---

## 3. Budget: Ryan's first word of an interruption to the robot silent

### 3.1 The table (state before the 2026-09-24 fix, then after)

| Term | Before the fix | After body 0.8.4 + brain 6f9c9b34 | Status | Source | Kind |
|---|---|---|---|---|---|
| (a) Onset → barge decision | "the 0.5 s decision gate" preceding every barge; the gates are `MIN_BARGE_SPEECH_RUN_S = 0.4`, `BARGE_TRUST_WORDS = 3`, cooldown 2.5 s | unchanged | measured (Part A, quoted in in-flight §6; constants read from code) | `bench/83/gx10-1/in-flight.md` §6; `brain/src/brain/gateway_voice/gates.py:105-120`; `body/src/body/shell/audio.py:267-268` | Constant, a trade (false barges on coughs and on the robot's own voice) |
| (b) Decision → cancel frame handed to the transport | **0 to 1,087 ms**: `send()` waits on a 64 KiB asyncio write buffer; 49,152 B must drain = 1.024 s at 48,000 B/s | the pacer keeps the link at ≤ 2.02 s beyond realtime, so the write buffer should not sit at its high water **[inferred, not yet measured]** | measured (before) | in-flight §4 | Architectural |
| (c) Cancel queued behind PCM on one FIFO socket; the Pi's reader parked in a no-timeout speaker write | pipeline depth **8.1 s** below the application + **3.0 s** speaker = 11.1 s; observed peak send-ahead **10.86 s** (n 450); audio ahead of the ear at the barge (lower bound) **p50 0.62 s, p90 2.69, p95 4.13, max 6.43** (n 89); 8 of 89 exceeded the 3 s buffer outright; 85.8 % of the socket's sending life spent blocked on the Pi's window | brain: `SEND_AHEAD_MAX_S = 2.0` → in flight ≤ **2.020 s** of audio beyond realtime; Pi: the reader hands PCM to a writer thread and returns within `PCM_HANDOFF_TIMEOUT_S = 0.25`; cancelled-run PCM dropped by the epoch guard on arrival | measured (before); code (after) | in-flight §1-§4; `protocol.py:64-109`; `app.py:1137-1171`; `audio.py:243-271`, `:3005-3029` | Architectural, fixed |
| (d) Pi reads the cancel → speaker cleared | the clear is an instant drop of the buffer (3.004 s cleared on both live barges); device output latency (64 ms plus a period) **unmeasured** | unchanged | measured (the clear); unmeasured (the device) | in-flight §2, §3; task 83 brief A.2 | Body |
| Whole span | 0.5 s + a tail reaching seconds on the worst ~10 % of barges; Ryan: "3-5 seconds" | ≈ decision gate + tens of ms **[inferred]**; **unverified until Ryan speaks** | — | in-flight §6; handoff commit 59ce8f99 | — |

### 3.2 Reading it

Before the fix, the whole of what Ryan heard as lag was (a) plus (c):
the cancel could not even be read by the Pi until every byte queued
ahead of it had played at 1×. The 3.0 s speaker high-water was the
visible half of (c); the other 8.1 s were kernel and asyncio buffers no
constant of ours governed (in-flight §4).

After the fix, two things bound (c) independently: the Pi's reader never
parks, so the cancel is read at network speed however much PCM is ahead
of it; and the brain never sends more than ~2 s ahead of realtime, so if
the reader ever parked again the tail is capped at 2 s. The trade in the
2.0 s is written out in `protocol.py:83-105`: pacing the socket also
throttles the producer on the serial path, and against 465 traces a
1.5 s bound would have inserted dead air into 20 replies (41.4 s total)
where 2.0 s inserts it into 13 (16.8 s) and 3.0 s into 4 (2.7 s).
**[measured, by simulation over real traces]**

What remains after the fix is (a), the decision gate, which is a
constant chosen against false barges, and the Pi's device latency, which
nobody has measured.

---

## 4. Which terms are which

**Constants chosen as trades** (a number somebody picked, with a cost on
the other side):

| Constant | Live value | Buys | Costs | Where the trade is recorded |
|---|---|---|---|---|
| `VAD_MIN_SILENCE_S` | 0.512 s (was 0.352) | fewer turns cut mid-sentence (9.8 % were, at 0.35) | +160 ms on every turn | in-flight §5; voice-gateway.md:281-286 |
| `BRAIN_FIRST_CLAUSE_MIN_S` → floor in chars | 2.0 s → 37 chars (refit says 34; a 24-char arm is defined and not published) | a first clause long enough to sound like a thought; fewer clause boundaries per reply (each costs a head silence) | ~0.65 s of decode before anything is sent | results 70 B.1-B.2; results 74 L; results 79 §7.5 |
| First-cut ceiling | 120 chars (was 70) | 92 % of split sentences now fit; fewer mid-thought openings | ~125 ms mean first audio on the 1 reply in 6 where it fires | results 74 L.3 |
| TTS `chunk_size` | 8 | +76 ms worst cushion, 0 underruns | +226 ms first byte against 4 | results 72 B.5 |
| `SEND_AHEAD_MAX_S` | 2.0 s | worst in-flight cancel under 2 s | dead air in 13 of 465 replies vs 4 at 3.0 s | protocol.py:83-105 |
| `SPEAKER_HIGH_WATER_S` | 3.0 s | underrun margin on the Pi | was the visible half of the barge tail; now cannot fill (the brain stops at 2 s) **[inferred]** | in-flight §4; audio.py:199 |
| `MIN_BARGE_SPEECH_RUN_S` / `BARGE_TRUST_WORDS` | 0.4 s / 3 words | no barge on a cough or on the robot's own voice | ~0.5 s before any cancel | gates.py:105-120; in-flight §6 |
| `PAUSE_SENTENCE_MS` | 200 ms (tail-subtracted) | prosody | audible on every sentence end, by design | invariants 8b; results 74 J, M |

**Engine properties** (they change only if the engine or model changes):

- Tier A: 237.9 ms fixed TTFT cost, 2,121 tok/s prefill, 25.5 tok/s
  decode (results 69 B.1). Block 1,600 (results 69 B.1).
- STT: 41 ms from commit to final (results 82 B.2); a third of
  utterances put their last word only in the final (results 82 B.3,
  replicated).
- TTS: 557-585 ms first byte, 78 % of it chunk-0 codec decode (results
  72 A.3); a 450-1,100 ms silent head on every clause that is the
  model's own (results 72 B.7b, results 78, results 85); one graph set
  per process so two syntheses can never overlap in one process (results
  78 Part C); 0.69 s of decode wall per second of audio (results 72
  B.2), with a ~90 ms per-chunk phase-1 waveform decode for the first
  ~2.4 s of each clause (results 72 "Where the inter-chunk time actually
  goes").
- Tier B: the gist call takes 3.9 s p50 (results 33 A.3.5; task 75
  brief) and drains the speaker by up to 2.9 s when it overlaps a
  synthesis (results 72 B.5, B.6).

**Architectural** (they follow from how the pieces are wired):

- The prompt tail (~230 ms of TTFT, 60 % ours) and the seal alignment
  (fixed at e0be9bbd, worth ~800 ms) (results 70).
- The two-request path: request 1 aborted at the clause boundary, a
  continuation request whose TTFT is 0.563-0.977 s (results 74 H.2
  citing bench/12 and results 65) and which arrives while clause 0 is
  being synthesised.
- The serial clause pipeline: clause N+1's synthesis starts only after
  clause N's last byte is sent (invariants 8b); irrelevant to what the
  ear hears because the buffer never drained at a boundary (0 of 491),
  but it is the reason `SEND_AHEAD_MAX_S` throttles the producer too.
- One FIFO websocket carrying both PCM and control frames to a
  single-threaded reader on the Pi (in-flight §1).
- The gist's yield to speech (`SpeechProbe`) removes 64 % of the
  exposure; the in-flight case is what is left (invariants file, task 75
  Part A).
- No end-to-end first-sound instrument (results 69 "Also recorded" 2).

---

## 5. The options that remain

Each option: what it buys, what it costs, what it risks, and the
measurement that decides it. Buys are against the budget in §2 and §3.

### 5.1 A second TTS process for true clause overlap — do not take

One line: the clause boundary has never emptied the speaker buffer (0 of
491 pairs, tightest margin +0.08 s; invariants 8b, task 71), so
overlapping synthesis with playback buys nothing audible, while a second
process costs ~5.6 GiB of gx10-2 memory plus device contention with Tier
B and the live TTS (results 78 Part C). The single-process lookahead is
dead code and task 84 removes it. **[measured; the conclusion is the
results files' own]**

### 5.2 The engine's head silence: fix it at the model, or trim it in the brain

This is the largest single term (~0.6 s on clause 0, and a pause of that
size before every later clause after its cover runs out).

**5.2a Brain-side onset trim, redesigned (task 80).** [proposal, partly
built]

- Buys: ~450-1,000 ms off the first sound of every clause (live onset
  positions p50 610 ms, `live-trim-record.md` §2), on the engine the
  robot actually uses, with no engine change.
- Costs: the trim is a per-clause scan at 10 ms frames; measured cost on
  sound was 14 ms on the first audible frame and 19.8 ms of tail on a
  cancel past the onset (results 74 H.3, H.5). Nothing else.
- Risks: Ryan reported clipped words while it was on, and that report is
  unexplained (results 74 K correction). A detector keyed on −50 dBFS
  RMS cannot tell 1,100 ms of silence from 800 ms of silence plus a
  300 ms quiet fricative (`live-trim-record.md` §5). No bound on the cut
  existed in the code; `CLAUSE_TRIM_HEAD_MAX_MS` bounded the scan (§8).
  Task 80 step 1 added `onset_ms`, `head_max_db` and a real cut-bound
  (commit 51134dc2).
- Deciding measurement: with the trim OFF, gather `onset_ms` and
  `head_max_db` over several hundred live clauses (119 arrived in three
  minutes of ledger, §2). If `head_max_db` on the bytes that would have
  been dropped sits at the engine's noise floor on nearly every clause,
  the trim is safe with a cut-bound near the population's p95; if a
  meaningful fraction reads −55 to −45 dBFS, the floor is too high and
  the design needs a ramp-aware onset (a `head_profile` ladder, §5).
  Then one listening arm with Ryan, trim on with the bound, judged on
  clipped words.

**5.2b Remove the head at the model level: a fine-tune, or a different
TTS model.** [proposal]

- Buys: the same ~0.5-1.0 s per clause with no risk of clipping, and it
  also removes the head from the mid-reply pauses that the trim only
  partly recovers.
- Costs: a fine-tune of the talker on clips without leading silence is
  unexplored work with no measured path on this box; a different model
  is a bake-off (results 05 ranked Fish first, Qwen3-TTS second, Kokoro
  third for Ryan's ear; Fish ran at half real time on GB10; Qwen3-TTS
  drifted voice on vLLM-Omni and is byte-stable on faster-qwen3-tts).
  Either invalidates the first-clause conversion constants, which are
  refitted per voice (invariant 8), and re-runs the migration checklist.
- Risks: voice quality (Ryan's judgement, the only instrument that
  found the clipping); real-time factor under load (results 05, 19);
  seed stability (results 72 B.3); a new engine's own unknown head.
- Deciding measurement: results 72 B.7's method (10 ms frames, −50 and
  −40 dBFS, on the same twelve clauses) on a candidate's stand-in,
  beside its first byte and cadence by results 72 B.2's protocol, and
  its cushion by B.5's cumulative-minimum definition; then Ryan's
  listening set as in results 72 B.4. A candidate that does not beat
  490 ms median head AND 580 ms first byte AND keeps 0/54 underruns at
  chunk 8 is not a candidate.

**5.2c The cheaper first-byte lever inside the current engine:
`chunk_size` 4.** [measured trade]

- Buys 226 ms of first byte on every clause (results 72 B.5).
- Costs the cushion: worst cumulative minimum −26.5 ms against +75.9 at
  8, cleared by a 50 ms prebuffer; the Pi holds 80 ms of prefill and a
  200 ms sentence pause covers it (results 72 B.5). Tier B contention
  drains seconds at either size and dwarfs the choice (results 72 B.5,
  B.6).
- Risks: rare events; n 54 says nothing under ~2 % (results 72 B.5). The
  Pi link's jitter is not in the bench.
- Deciding measurement: body 0.8.4's `underruns_speech` per reply
  (contract v2 §`speaker_report`) over a week at 4 against the same week
  at 8, on Ryan's replies only.

### 5.3 Speculative synthesis of the first clause before the text is final

The model's stream is never revised, so "before the text is final" means
"before the cutter has seen a clause boundary past the floor". Three
shapes:

- **A lower floor (the 24-char arm).** [defined, not published] Buys
  some of the 645 ms first-clause wait: at 25.5 tok/s, 13 fewer
  characters is roughly 100-150 ms **[inferred]**, not the whole leg.
  Costs another clause boundary per reply, and every boundary costs a
  head silence (~0.5 s) plus a tail (~165 ms) plus the pause, most of
  which is covered by the previous clause's buffered audio but not when
  the first clause is short (task 29's audible underrun was a short
  opening clause; DESIGN-SUMMARY §8). Risks mid-thought openings
  (results 74 L). Deciding measurement: results 74 M's boundary table
  by terminal mark, before and after, and Ryan's ear; the constants and
  the seconds value move as one publish (results 70 B.2).
- **A fragment sent to TTS before any boundary.** [proposal] Buys up to
  the full 645 ms. Costs: the lock is structural, so the fragment's
  synthesis blocks the real first clause's for its whole generation
  (results 78 Part C), and the fragment carries its own 0.5 s head and
  0.58 s first byte. Net gain is doubtful and unmeasured; the risk is
  prosody on a fragment. Not recommended before 5.2 lands.
- **A pre-rendered opener.** [proposal] The body already plays fillers
  and an ack chirp (DESIGN-SUMMARY §8, phase 5). Playing a short rendered
  word at `final` puts a sound in the room ~0.4 s after eos and hides
  most of legs 4-7. Costs the character of the voice; risks overlap with
  the real first clause if it is not cut when clause 0's PCM arrives.
  Deciding measurement: Ryan's judgement, nothing else.

### 5.4 A smaller or faster Tier B for the gist

- The harm: +814 ms p50 (+2,864 p90) on clause 0's first byte when a
  gist is in flight, 1 reply in 48 (invariants file, task 75 Part A).
  The gist takes 3.9 s p50 (results 33 A.3.5; task 75 brief).
- What the handoff says and results do not yet: the 3.9 s is 97 percent
  decode of ~73 output tokens, and Tier B is a BF16 4B with no smaller
  model on disk (commits e4a08c0b, 00832b9e). Unrecorded; results 75
  does not exist.
- Options: (i) halve the gist's answer (a prompt change; if the
  handoff's split is right this halves the call and the exposure)
  [proposal]; (ii) cancel the in-flight gist when a voice run begins
  (task 75's goal; Ryan's 2026-09-19 ruling permits event loss to avoid
  a delay over 1 s) [proposal, brief exists]; (iii) a smaller Tier B
  model [proposal; nothing on disk].
- Costs and risks: (i) a shorter gist is a product change to what the
  room model records; (ii) a cancel mid-decode leaves the
  client-disconnect abort invisible to the dead abort counter (results
  78 correction: use `time_to_first_token_seconds_count` minus
  `request_queue_time_seconds_count`).
- Deciding measurement: `t_engine_first_byte_ms − t_request_ms` on
  clause 0, split by gist-in-flight vs clear, before and after (the
  instrument exists and is named in the invariants file), plus the 1 Hz
  record's Tier B line (results 78 Part D).

### 5.5 Lower the silence wait, or build a smarter endpointer

- The wait is now 0.512 s, set on Ryan's word after 9.8 % of turns were
  cut at 0.352 (voice-gateway.md:281-286; in-flight §5). Lowering it
  back buys 160 ms and re-buys the cut-offs. Not a lever on its own.
- A text-based endpointer ("commit when the partial stops growing")
  would truncate the third of utterances whose last word arrives only
  with the final (results 82 B.3, 4 of 12, replicated). For the other
  two-thirds the full text was in hand ~60 ms after end of speech, so
  the ceiling on the saving is the wait minus ~60 ms, on two-thirds of
  turns (results 82 "The ceiling on a faster endpointer"). The partial
  lag itself is unmeasured (results 82 B.5 retraction).
- A learned end-of-utterance vote: the only EOU model on the box fires
  after end of speech, has no timestamp and no GGUF for the recommended
  runtime (REWRITE-PLAN §6.2, task 04); Smart Turn was never deployed
  (voice-gateway.md "Not found").
- Proposal: a two-vote endpointer, VAD silence at 0.512 s OR (text
  stable for X ms AND the text ends on a sentence-shaped boundary), with
  the VAD path as the backstop; and, because a stall in the partials
  looks like stability, the text vote must be refused when the STT's
  partial cadence has stopped. **[proposal]**
- Deciding measurement first: task 87's stand-in arms (chunk and
  right-context settings) on whether the missing last word is a setting
  or the model. Then the two-vote arm judged on the `turn_cut` cut-off
  rate, whose post window must first be extended past 0.5 s because 26
  of 31 cut turns were still voiced at its last frame (in-flight §5,
  censored).

### 5.6 The Pi speaker high-water as a barge-latency versus underrun-margin trade

- Before 2026-09-24 the 3.0 s buffer was the visible half of the barge
  tail and the trade was real (`bench/80/gx10-1/behind-ms.md`: the
  buffer is genuinely full at every reply's end; "the latency of a
  STOP").
- After the send-ahead bound of 2.0 s the brain never hands over more
  than ~2 s of unplayed audio, so a 3.0 s buffer cannot fill and the
  high-water no longer binds on a barge; the trade has moved to
  `SEND_AHEAD_MAX_S`, whose table is in `protocol.py:94-100`. **[inferred
  from code; unverified]** Lowering `SPEAKER_HIGH_WATER_S` further buys
  nothing on barge and removes margin if the pacer is ever turned off
  (`BRAIN_VOICE_SEND_AHEAD_MAX_S=0` is the way back).
- Deciding measurement: `behind_ms` and `buffered_max` on body 0.8.4's
  `speaker_report` after the fix (if `buffered_max` stops sitting at
  48,000 the inference above is confirmed); `underruns_speech` per reply
  for the margin; and per barge, `speaking_audio_ms − heard_through_ms`
  on `speech_dropped` once `heard_through_ms` is written to the row
  (in-flight §6, one field, no Pi change).

### 5.7 Shortening the 238 ms TTFT floor or the first-clause generation time

- The 238 ms fixed cost is the engine's (results 69 B.1); it moves only
  with the engine, and results 69 Part C says both model and engine
  stay. MTP is off because the drafter withholds a cached block
  (invariant 2); on the earlier box it traded 1.2 s of TTFT for 3 tok/s
  (results 03, DESIGN-SUMMARY §8), and it is unmeasured on this engine.
- The variable part, ~230 ms of tail: results 70 A.3b names the change
  (coarsen `## Now` and recall's minute stamps, bucket the room block's
  "seen N s ago" so `## Self` becomes cacheable) and states it as a
  ceiling, not a prize. [proposal, defined]
- First-clause generation (645 ms): the levers are the floor (5.3) and
  the decode rate (engine). Continuous generation, dropping the
  two-request path, does not move first sound; it removes the
  continuation's 0.56-0.98 s TTFT from clause 1's text path, and results
  69 Part C ranks it third. Deciding measurement for it: `produce_ms`
  against `audio_seconds` on clause 1 (results 74 Part A's tell), which
  today shows no text stall.

---

## 6. Recommended order, and the instruments each step needs first

Order is by (size of the term) × (confidence the fix is safe) ÷ (cost),
with the instrument gating each step.

| Step | What | Term attacked | Instruments that must exist first |
|---|---|---|---|
| 1 | **Verify the barge fix that is live** (body 0.8.4 deployed 04:34Z, brain restarted 04:35:19Z with the 2.0 s bound and the 0.5 s wait, commit 59ce8f99). Ryan interrupts the robot a few times and says whether it stops sooner. | §3 (c), the tail of seconds | `heard_through_ms` written onto `speech_dropped` beside `barge_position_source` (in-flight §6); `speaker_report.end_reason = cancelled` and `cleared_samples` from 0.8.4 (contract v2). No design change. |
| 2 | **Build the end-to-end first-sound instrument.** Fix `eos_to_first_heard_ms` so it anchors on the VAD's `speech_end` and ends on the Pi's `playback` position (results 69 "Also recorded" 2); extend `turn_cut`'s post window past 0.5 s (in-flight §5). | none directly; every later step is judged by it | A per-turn leg table on Ryan's turns: eos→commit, commit→final, final→request 1, TTFT, first token→clause, clause→first byte, first byte→first heard. Populations by `session_id`, bench excluded. |
| 3 | **The head silence (5.2).** Gather `onset_ms` and `head_max_db` with the trim off for about a week; decide trim-with-bound versus model-level from the distribution; one listening arm with Ryan. | leg 7, ~0.6 s on clause 0 and every later clause | task 80 step 1's fields (live at 51134dc2), a `head_profile` ladder if the floor question is not settled by `head_max_db`; a stand-in for any candidate engine; results 72 B.7's frame method as the fixture. |
| 4 | **The gist (5.4).** Shorten its answer or cancel it in flight (task 75); record the decode share into a results file first. | leg 6'', +0.8 s on 1 reply in 48 | clause-0 `t_engine_first_byte_ms − t_request_ms` split by gist state; the 1 Hz record's Tier B line; the working abort instrument (TTFT count minus queue count). |
| 5 | **The endpointer (5.5).** Task 87 first; then the two-vote arm. | leg 1, up to ~0.3-0.45 s on two-thirds of turns | task 87's table; the extended `turn_cut` window; a constructed-silence clip for any lag claim (results 82 B.5 retraction). |
| 6 | **First-clause floor arm and `chunk_size` 4 (5.3, 5.2c).** | legs 5 and 6, ~0.1-0.2 s each | results 74 M's boundary table; `underruns_speech` per reply on the Pi; the refit constants and seconds value published together (results 70 B.2). |
| 7 | **The tail (5.7).** A.3b as defined in results 70. | leg 4', ≤ 230 ms | the brain's `prefix_tokens` compared against the engine's `prompt_tokens` at every warm (results 70 "Next-slice item"), so a displaced block is seen. |
| — | **Not taken:** a second TTS process (5.1); the lookahead (removed by task 84); lowering the VAD wait alone; lowering `SPEAKER_HIGH_WATER_S` (5.6). | | |

Two rules from the results files that apply to every step: a lever's
first arm is replicated before it is reported (results 78), and a
population is defined by cause, never cleaned by value (results 70 B.1).
And Ryan's ear is the only instrument in the record that has measured
what a listener hears (results 74 K); every arm ends with it.

---

## Planning-session notes on this draft (2026-09-24)

- Step 4's "cancel it in flight" is already live (task 75 Part B, brain
  23:00:39Z and perception 23:01:11Z on 2026-09-23); the step reduces to
  the shorter answer (Ryan has accepted it in principle, pending the
  before-and-after pairs) and to recording the decode share (results 72
  B.8) and results 75, which is being written.
- The 0.5 s wait is Ryan's decision of 2026-09-24 03:3xZ; the 9.8
  percent is the turn_cut count on 316 turns (bench/83/gx10-1/
  in-flight.md §5).
- "Results 75 does not exist" was true at drafting; it is being written
  by gx10-1 on 2026-09-24.
