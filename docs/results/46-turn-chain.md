# Task 46 Part A: the turn's chain, the dark 1,079 ms, and the like-for-like table

**Box:** gx10-1. **Reads only** — no code, no edits to source, nothing restarted, no
turn sent to the live session. Raw under `bench/46/gx10-1/`. Written 2026-09-18
22:0x–22:5xZ against `docs/tasks/46-turn-chain.md` Part A and
`docs/results/44-speech-latency.md`'s decomposition.

**Population, stated once and carried on every row below:** *his turns* means Ryan's
own spoken turns; *harness* means a scripted ten-turn arm. They are never put in the
same column. Every figure is marked **VERIFIED** (read from a row or a line),
**INFERRED** (derived from two verified quantities), or **ESTIMATE**.

---

## The headline, before the detail

**Two of results 44's three headline claims about the dark span do not survive
re-reading the rows, and the correction makes the answer to Ryan smaller and
cleaner.**

1. **`submit` has a writer** — `session.py:2657` — and it is *dead code on the
   deployed topology*, not missing. VERIFIED.
2. **The 1,079 ms "spanned by no mark pair" was a residual**, computed as
   `3,838 − 398 − 951 − 738 − 593 − 79`, on the assumption that the model's
   TTFT is *disjoint* from `final → first token`. **It is nested inside it.**
   Measured directly from the rows, `final → attach` is **1,838 ms** median
   (n=17), and it decomposes with **no** dark residual. VERIFIED.
3. **The 951 ms TTFT pooled two populations.** `consumer=turn, session=reachy`
   over the window is n=36, but that is **18 runs × 2 calls**. The *first* call of
   each run — the only one that can produce the first word — has TTFT **1,463 ms**
   (n=18); the continuation calls have **337 ms** (n=18). 951 ms is the median of
   the two pooled. VERIFIED.

**That is a fourth instance today of the rule this project earned tonight**: a table
with a column that separates the populations (`tags.run_id`, here: first call vs
continuation) was grouped without it.

---

## A.1 — the mark table

Source: `brain/src/brain/gateway_voice/marks.py`, `brain/src/brain/gateway_voice/session.py`.

### `_ANCHOR_ORDER` (`marks.py:122-130`) and `_CHAIN` (`marks.py:133-156`)

`_ANCHOR_ORDER` is `speech_end, commit, final, submit, attach, first_clause,
first_audio` — seven names. `MARK_NAMES` (`marks.py:95-119`) is the superset of
thirteen; `queued`, `floor`, `first_delta`, `last_audio`, `first_heard` are marks but
**not anchor candidates**. `_CHAIN` is fifteen segments.

### Writers, sockets, readers

| mark | writer (file:line) | socket | read by |
|---|---|---|---|
| `speech_end` | `session.py:1281` | **mic** | anchor #1; every `eos_*` |
| `first_partial` | `session.py:1461` | **mic** | `eos_to_first_partial_ms` |
| `commit` | `session.py:2514` | **mic** | anchor #2; `eos_to_commit_ms` |
| `final` | `session.py:2538` | **mic** | anchor #3; `eos_to_final_ms`, `final_to_send_ms` |
| `submit` | **`session.py:2657`** — a writer **exists** | **mic, and only when `drive=1`** | anchor #4; `final_to_send_ms`, `send_to_first_delta_ms` |
| `attach` | `session.py:1688` | **driven** | anchor #5; `attach_to_first_clause_ms`, `attach_to_first_audio_ms` |
| `queued` | `session.py:1683` | **driven** | `queued_to_floor_ms` |
| `floor` | `session.py:1681` **and** `:1890` | **driven** | `queued_to_floor_ms` |
| `first_delta` | `session.py:1812` (driven) **and** `:2714` (drive=1 only) | **driven** / drive | `send_to_first_delta_ms`, `first_delta_to_first_clause_ms` |
| `first_clause` | `session.py:2830` | **speaking** (driven) | anchor #6; four segments |
| `first_audio` | `session.py:2231` | **speaking** | anchor #7; five segments |
| `last_audio` | `session.py:2164` | **speaking** | `audio_ms` |
| `first_heard` | `session.py:3243` | **speaking only** | `eos_to_first_heard_ms`, `first_audio_to_first_heard_ms` |

**No mark has "no writer".** The brief's premise — *"`submit` has no writer
anywhere"* — is corrected: `session.py:2657` stamps it inside `submit_turn`, but
`_emit_final` returns at `session.py:2578` when `not self.drive`, and **the deployed
microphone is `drive=0`** (`session.py:381`, docstring `session.py:2626`). The mark
is unreachable, not absent. VERIFIED.

### Why the three segments are n=0 — and they are n=0 for **three different reasons**

| segment | why | class |
|---|---|---|
| `final_to_send_ms` | both marks are on the **same** (mic) socket; `submit`'s writer is fenced off by `if not self.drive … return` (`session.py:2578`) | **writer present, dead path** |
| `send_to_first_delta_ms` | (a) `submit` never stamped, as above; (b) even given it, the only reachable `first_delta` writer on a `drive=0` session is `session.py:1812`, on the **driven** socket — a different `self.marks` dict, a different row | **dead path + cross-socket** |
| `queued_to_floor_ms` | **neither.** Both writers are live on the driven socket. `queued` is written only in the `else:` of `if not self._queued:` (`session.py:1670/1682`), and `self._queued` is true only when a second reply arrives while one is still speaking. **A single speaker never contends, so the branch is never taken and `_ms` returns `None` (`marks.py:159-162`).** | **n=0 means zero overlap** |

**Results 44:790-791 says all three are n=0 because *"nothing writes their marks"*.
That is wrong for `queued_to_floor_ms`** — its n=0 is the instrument reporting the
absence of contention, which is what `marks.py:90-94` says it is there to prove.

### The synthesised `eos` — confirmed, and it must not be quoted

`marks.py:196-203`: `eos` is **not a mark**. It is an alias installed into the lookup
dict, pointing at whichever `_ANCHOR_ORDER` name won. On a driven row no mic mark
exists, so `attach` (`marks.py:127`) wins and **every `eos_*` column on that row is
measured from attach**. VERIFIED, and visible in the raw: the driven row at
21:43:32.018Z carries `eos_to_first_heard_ms: 1320.01` where the true
eos→first-heard for that turn is **2,913 ms**.

### The key each row carries, and the join

| | mic row | driven row | `model_gateway` row |
|---|---|---|---|
| `run_id` | **`null`** | `rfcf5d04b93ec` | `tags.run_id` |
| `session_id` | `reachy` | `reachy` | `tags.session` |
| `socket_id` | `ee7fa02a` | `ee7fa02a` | — |
| `anchor` / `anchor_ts` | `speech_end` / eos | `attach` / attach | `ts` = **completion**, start = `ts − total_ms` |

**The mic row's `run_id` is null** (`session.py:3350` passes `self._turn_run_id`,
never assigned on a `drive=0` socket), so the two rows share **only `session_id` and
a timestamp**. VERIFIED from the raw rows in
`bench/46/gx10-1/turn_marks-21_43-21_57.jsonl`.

**No production code joins them.** `turn/why.py:459-504` is the nearest thing and is
deliberately not a join — it *requires* `run_id is None` (`:496-497`) so it only ever
selects the mic row. The join is bench-script only and by nearest timestamp:
`bench/15/partD/20-ryan_turns.py:103-123` and `bench/26/gx10-1/partE/20-ryan_turns.py:118-119`.
`bench/10/pi_summary.py:249` groups by `run_id` and therefore **silently drops every
deployed mic row**. Results 44:785's "joined on `anchor_ts`" is accurate as a
description of the analysis, not of the code.

**The one key that would join all three tables already exists and is already
written**: `run_id`, on the driven row and on `tags.run_id` of the `model_gateway`
row. Only the mic row lacks it.

---

## A.2 — what the 1,079 ms is made of: it dissolves

**Method.** The 18 mic rows and 18 driven rows of 21:43–21:56Z, paired by taking the
earliest driven `attach_ts` after each mic row's `final`; then each driven row's
`run_id` matched to its `model_gateway` rows on `tags.run_id`. 17 of 18 paired (one
mic row at 21:45:30 has no driven partner inside the window boundary). Script and
output: `bench/46/gx10-1/decompose.py`, `decompose.txt`.

### The chain as the rows actually give it, his turns, n=17

| segment | median | how |
|---|---:|---|
| eos → STT final | **399 ms** | mic `marks_ms.final` — **VERIFIED** |
| final → engine call sent | **44 ms** | `(mg.ts − mg.total_ms) − final` — **INFERRED** (start reconstructed) |
| engine call sent → model's first token | **1,463 ms** | `ttft_ms`, **first call of the run only**, n=18 — **VERIFIED** |
| model's first token → driven `attach`/`first_delta` | **≈303 ms** | residual, tight across turns (−277 to −403) — **INFERRED** |
| first_delta → first clause | **739 ms** | driven `marks_ms` — **VERIFIED** |
| first clause → first audio | **591 ms** | driven `marks_ms` — **VERIFIED** |
| first audio → heard | **75 ms** | body stamp — **VERIFIED** |
| **eos → first audio (sent)** | **3,748 ms** | joined — **VERIFIED** |
| **eos → first heard** | **3,805 ms** | joined — **VERIFIED** |

`final → attach` measured end to end is **1,838 ms** median. `44 + 1,463 + 303 =
1,810`. **There is no dark residual left.** The 1,079 ms was the arithmetic
consequence of treating a nested TTFT as an additive segment.

### The three sub-segments the brief asked for

**1. The ingest's final → the turn's submission — bounded at ~44 ms, and the gate is
0.1–0.5 ms.** The `brain.turn.gates` ledger row carries its own cost:

    2026-09-18T21:43:19.863Z  {"kind":"gate","session_id":"reachy","speaker":"speaker_1",
      "trigger":"voice","admit":true,"gate":"presence:present rest:awake floor:name",
      "trace":["presence:present","rest:awake","floor:solo"],"ms":0.4}

Nineteen gate rows in the window: `ms` ∈ {0.1 ×1, 0.2 ×5, 0.3 ×3, 0.4 ×5, 0.5 ×3,
6.9, 11.2}. **The presence gate, the rest gate and the name/floor gate together cost
under 1 ms on 17 of 19 admissions.** VERIFIED. The fixups are inside the same 44 ms
and are **not separately bounded** — there is no per-fixup stamp, and I am not
apportioning the 44 ms between them.

**2. Submission → the engine's ack — CANNOT BE BOUNDED.** There is no ack mark and no
ack log line. `ttft_ms` is measured by the gateway around its own call, so ack is
inside it and invisible. **Said rather than apportioned.**

**3. Ack → first token — 1,463 ms, first call only.** This is the segment that
carries the weight, and §A.3 ranks what is in it.

### The journal, two turns, with stamps

**Turn 1 — `rfcf5d04b93ec`, eos 21:43:19.374Z**

    21:43:19,726  brain.gateway_voice.turn_end: voice: VAD speech_end at audio 4.160 s
                  (end of speech 3.808 s, 1.54 s voiced)
    21:43:19,860  brain.gateway_voice.session: voice: turn ended (silence:0.35): 'Hi Richie, how are you?'
    21:43:19,863  brain.turn.gates ledger: admit true, gate "presence:present rest:awake floor:name", ms 0.4
    21:43:20,927  brain.scheduler: yield: ambient jobs held (first token of rfcf5d04b93ec)
    21:43:20,968  brain.gateway_voice.session: voice: socket ee7fa02a attached as driven speech (reply 1 on this socket)
    21:43:32,017  brain.scheduler: yield: ambient jobs resumed after 11.09s (audio.end)

    ledger model_gateway  ts 21:43:21.613Z  ttft_ms 777.06  total_ms 1731.54  priority 0  method stream_turn
      -> call sent 21:43:19.881Z (final + 22.1 ms);  first token 21:43:20.658Z;  attach + 309 ms

**Turn 2 — `rc91385cf1b04`, eos 21:43:54.317Z**

    21:43:54,669  brain.gateway_voice.turn_end: voice: VAD speech_end at audio 39.104 s
                  (end of speech 38.752 s, 1.44 s voiced)
    21:43:54,716  brain.gateway_voice.session: voice: turn ended (silence:0.35): 'What are you looking forward to?'
    21:43:54,722  brain.turn.gates ledger: admit true, gate "presence:present rest:awake floor:solo", ms 0.4
    21:43:54,724  brain.turn.engine: speaker binder: speaker_1 is face 450ed9 -- Ryan on turn 5147 (confidence 0.98)
    21:43:56,550  brain.scheduler: yield: ambient jobs held (first token of rc91385cf1b04)
    21:43:56,557  brain.gateway_voice.session: voice: socket ee7fa02a attached as driven speech (reply 2 on this socket)

    ledger model_gateway  ts 21:43:57.192Z  ttft_ms 1506.38  total_ms 2440.78  priority 0  method stream_turn
      -> call sent 21:43:54.751Z (final + 34.8 ms);  first token 21:43:56.258Z;  attach + 299 ms

### One structural finding that falls straight out of the journal

**The ambient yield closes at the first token, not at the turn's start.** Every hold
line in the window reads `yield: ambient jobs held (first token of r…)` — 21:43:20,927;
21:43:56,550; 21:44:12,516; and so on for all 18 runs (`bench/46/gx10-1/journal-21_43-21_57.txt`).
**So the entire eos → first-token window — 1,906 ms of his 3,748 — is the one stretch
of the turn during which ambient jobs are *not* held.** VERIFIED from the lines.

`brain.turn.engine` does abort what is already in flight at turn start:
`yield: 1 in-flight ambient call(s) aborted for a voice turn on session reachy
(appraiser)` at 21:45:30,519 · 21:48:03,031 · 21:48:22,125 · 21:55:02,991 and
`(warm)` at 21:55:59,970 — **5 of 18 turns, 28 %**. Their first-call TTFT
(1,462/1,464/1,462/1,902 ms) is **indistinguishable from the 13 clear turns'
(median 1,445 ms)**. So on this window, an in-flight ambient call at turn start does
**not** explain the TTFT. n=17, one window; not a refutation of the hazard, a
measurement that fails to find it here.

---

## A.3 — the like-for-like table

### First, the figure Ryan is remembering, and whose it was

> *"that still does seem quite a bit slower than when we originally tested, I think we
> were getting <1.5s"*

**The only sub-1.6 s `eos → first audio` figure in the record is 1.597 s, and it is a
harness figure, not his.** `docs/results/28-qwen-single-box.md:2082` — Part E.3, the
**ten-turn harness arm** on an aligned prefix, p50 1.597 s, p90 3.033 s; cross-cited
at `:1963` and `:1975` as `[E]`.

**His own turns that same hour were 2.175 s** — `docs/results/28-qwen-single-box.md:2125`,
Part E.4, **nine of his spoken turns**, 04:34:30–04:43:00Z on 2026-09-11. And the
2.528 s that planning attached to task 28 is **task 26's**, not task 28's:
`docs/results/28-qwen-single-box.md:1975` marks `[C]` as *"Task 26 … Ryan's own turns
n=6 first audio p50 2.528 s"*, on the **DeepSeek pair**, a different brain.

**So there is no hour on record in which Ryan's own first word arrived in under
1.5 s.** The closest his turns ever came is 2.175 s. Comparing tonight to 1.597 s
would overstate the regression by 578 ms and would compare a scripted arm to a man
talking.

### The table — population and span on every row

| # | population | span | figure | when | engine and load state |
|---|---|---|---:|---|---|
| 0a | **his turns**, n=6 warm-cache (of 9 spoken) | eos → first audio **PLAYED** | **5.030 s** p50 (p95 6.432) | 2026-09-06 07:14–07:17Z | 27B, single box, all five engines co-resident; no perception; Pi ran its own clobber gate. `09:1935`, `:2090`. **A different anchor — played, not sent** (`10:2028`) |
| 0b | harness, LibriSpeech ×10 | eos → first audio **sent** | **5.463 s** p50 (p95 6.619) | 2026-09-06 09:52–09:59Z | same box; *"no human turn landed in any window"* (`10:2777`). `10:2020` |
| 0c | harness, **n=1 — a single utterance** | eos → first audio sent | **1.705 s** | 2026-09-08 02:23Z | 27B, two-box on the new /30 fabric (RTT 0.3 ms). `21:1816`, `:1805`. **NOT a median — one turn, one clause, 1.2 s of audio. Do not put it in a p50 column** |
| 1 | **his turns**, n=21 (15 FINAL) | eos → first audio | **2.863 s** p50 (p90 7.639) | 2026-09-07 02:59–03:05Z | Gemma 27B, **single box** — task 15 predates the speech move (`28:2029`); room quiet, replies short (`15:961`); no perception. `28:1973` `[A]` |
| 2 | **his turns**, n=21 | send → first delta (TTFT) | **0.609 s** p50 | same | same. `28:1973` `[A]` |
| 3 | harness, 10/pass ×2 | eos → first audio | **2.210 s** p50 | task 19 | two-box speech, remote (B1+B2). `28:1974` `[B]` |
| 4 | harness | TTFT | **0.866 s** | task 19 | same. `28:1974` `[B]` |
| 5 | **his turns**, n=6 | eos → first audio | **2.528 s** p50 | task 26 | **DeepSeek pair**, prompt 13.0–14.0 k. `28:1975` `[C]` |
| 6 | **his turns**, n=6 | TTFT | **0.550 s** p50 (max 3.737) | task 26 | same. `28:1975` `[C]` |
| 7 | harness, 10/10 | eos → first audio | **2.391 s** p50 | task 26 | DeepSeek pair, ten-turn arm. `28:1975` `[C]`, `28:2148` |
| 8 | harness, 10/10 | TTFT | **0.792 s** p50 | task 26 | same. `28:2148` |
| 9 | harness, 9 clean of 10 | eos → first audio | **2.146 s** p50 (p90 3.718) | 2026-09-11 | Qwen3.8-Flash-Next one box, **unaligned** prefix. `28:2082` E.1 |
| 10 | harness, 9 clean | TTFT | **0.789 s** p50 | same | same. `28:2079` E.1 |
| 11 | harness, 7 clean of 10 | eos → first audio | **1.597 s** p50 (p90 3.033) | same | Qwen one box, **aligned** prefix. `28:2082` E.3 — **this is the ≤1.5 s he remembers, and it is not his** |
| 12 | harness, 7 clean | TTFT | **0.424 s** p50 | same | same. `28:2079` E.3 |
| 13 | **his turns, n=9** | **eos → first audio** | **2.175 s** p50 (p90 2.338) | **2026-09-11 04:34–04:43Z** | **Qwen one box; prompt p50 16,383 tok; container `d2f6b61d`; NO perception anywhere on the box (`28:1662`, `:1690`); NO ambient speech — *"Ryan was talking to his robot"* (`28:1295`); engine at vLLM's default `fcfs` — `--scheduling-policy` was ABSENT from the launch line (`28:1806`, `:1824`)** (`28:2124-2126`) |
| 14 | **his turns, n=9** | **TTFT** | **0.413 s** p50 | same | same. `28:2124` |
| 15 | **his turns, n=9** | eos → final | **0.397 s** p50 | same | same. `28:2123` |
| 16 | synthesis only | clause → first audio chunk | **562–595 ms** across five arms | 2026-09-11 | `28:1043`; E.2 cells 574.8 / 563.5 / 586.5 ms (`28:1980`) |
| 17 | engine-side probe, n=10 | send → first delta | **0.441 s** p50 | **2026-09-18 03:26Z** | **tonight's engine**, container `b382dd59`, 13.2 k warm prefix, priority 1, no tool specs, filler prompt. `41:1041-1046` |
| — | | | | | |
| 18 | **his turns, n=17** | **eos → final** | **0.399 s** | **2026-09-18 21:43–21:56Z** | tonight (below) |
| 19 | **his turns, n=18** | **TTFT, first call of the run** | **1.463 s** | tonight | tonight |
| 20 | **his turns, n=17** | **first clause → first audio** | **0.591 s** | tonight | tonight |
| 21 | **his turns, n=17** | **eos → first audio** | **3.748 s** | tonight | tonight |
| 22 | **his turns, n=17** | **eos → first heard** | **3.805 s** | tonight | tonight |

**Tonight's engine and load state** (rows 18–22): Qwen3.8-Flash-Next one box,
container `b382dd59` (the MTP-0 return launch of 2026-09-11T15:53:54Z, `41:975`);
**perception enabled on this box since task 33, 2026-09-13** — it existed nowhere in
any measurement of tasks 09–29 (`28:1662`, `:1690`), and results 41 measures its cost
directly: decode **23.661 tok/s with perception OFF (n=11) against 21.159 ON (n=43),
zero overlap between the two states** (`41:1615-1617`), *"the dominant single factor"*
(`41:1630`). Its GPU duty is **not** a flat level — 0–7 %, 2–16 %, 0–21 % by phase
(`41:1651`), which walks back arm 1's "flat 12 %"; **twelve ambient consumers** sharing Tier A, most of them
cold on every call (`44:196-201`); **`--scheduling-policy priority` live only since
07:32Z today** (`44:206`), which orders the queue and does not preempt
(`44:206-208`); prefix **aligned and hitting** — the journal shows
`prefix alignment: 12870 → 13600 … 20014 → 20800 tokens` with `cached 14,400–19,200`
against `prompt 16,010–20,814`, 9 tool specs on every request.

### His own first word, every hour it was ever measured, one span

    eos -> first audio, HIS OWN SPOKEN TURNS only:

      2026-09-06  5.030 s  (n=6, PLAYED -- the only played figure; 09:1935)
      2026-09-07  2.863 s  (n=17, 27B, single box; 28:1973 [A])
      2026-09-10  2.528 s  (n=6, DeepSeek pair; 26:361)
      2026-09-11  2.175 s  (n=9, Qwen one box, fcfs, no perception; 28:2126)
      2026-09-18  3.748 s  (n=17, tonight)         eos -> first HEARD: 3.805 s

**His best hour on record is 2.175 s and it has never been under 1.5 s.** Tonight is
1.573 s above his best, and still 1.2 s below the first hour anyone measured.

### The growth on HIS turns, ranked by the numbers

Row 13 → row 21, **the same population and the same span**:

    eos -> first audio, his own turns:   2.175 s (2026-09-11)  ->  3.748 s (tonight)
                                                       growth  =  +1.573 s

| rank | where the growth sits | then → now | share of +1,573 ms | class |
|---:|---|---|---:|---|
| **1** | **TTFT, first call of the run** | 0.413 s → **1.463 s** | **+1,050 ms — 67 %** | VERIFIED both sides, same population |
| **2** | everything else, pooled | 1.762 s → 2.285 s | +523 ms — 33 % | INFERRED by subtraction |
| **3** | eos → STT final | 0.397 s → 0.399 s | **+2 ms — 0 %** | VERIFIED. **The STT is exonerated** |
| **4** | clause → first audio (TTS synthesis) | 0.562–0.595 s → 0.591 s | **≈0 ms** | VERIFIED. **The TTS is exonerated** |

**The +523 ms of rank 2 cannot be split further**, because `first_delta → first_clause`
(739 ms tonight) and `first token → attach` (≈303 ms tonight) **had no mark pair on
2026-09-11 either**. Named, not apportioned.

### Ranking the candidates inside the +1,050 ms of TTFT

| rank | candidate | the number that says so | verdict |
|---:|---|---|---|
| 1 | **Contention for Tier A from work that did not exist in September 11's hour** | perception costs **10.6 % of decode with zero overlap between ON and OFF** (`41:1615-1617`), and there was **no perception daemon and no ambient speech at all** in task 28's hour (`28:1662`, `:1690`, `:1295`); **twelve** ambient consumers, most missing the cache on every call, `episodic.curate` 19,479 ms, `mind.preoccupation` 16/16 missed at 4,303 ms (`44:196-201`); and **ambient jobs are held only from the first token onward** — the whole 1,906 ms eos→first-token window is unprotected (journal, all 18 runs) | **Leading, UNPROVED.** Cannot be bounded without stopping perception |
| 2 | **Something between the gateway's call and the engine's decode** | the same engine measured **0.441 s** engine-side TTFT on a 13.2 k warm prefix at 03:26Z **today** (`41:1041-1046`) against **1.463 s** through the gateway tonight. **~1.0 s of tonight's TTFT is not the engine's floor.** But the probe carried **no tool specs, a filler prompt, priority 1** | **Strong, and the cheapest next read** |
| 3 | **Prompt size and the 9 tool specs** | prompt p50 **16,383 tok** on 2026-09-11 (`28:2126`) vs **16,010–20,814** tonight (journal). Comparable at the low end, ~25 % larger at the top. Cache hit 90–100 %, monotonic (`44:107-110`) | **Weak alone**; cannot explain 3.5× |
| 4 | **An ambient call in flight at his turn's start** | 5 of 18 turns aborted one (`appraiser` ×4, `warm` ×1). Their TTFT median **1,464 ms** vs the 13 clear turns' **1,445 ms** | **Not found in this window.** n=17 |
| 5 | **The engine container change** | `d2f6b61d` (E.4's hour) → `b382dd59` (tonight); decode 15 % down (`41:975`) — **but TTFT reproduced** at 0.441 s (`41:1041`) | **Refuted for TTFT** |
| 6 | **The scheduler policy** | **The opposite of a cause.** Task 28's engine ran vLLM's default **`fcfs`** (`28:1806`, `:1824`) and still returned 0.413 s; `priority` is live only since 07:32Z today (`44:206`) and orders the queue without preempting (`44:206-208`) | **Refuted as a cause.** It can only have helped |

**No winner is named.** Rank 1 and rank 2 are the two that survive, they are not
exclusive, and **rank 2 is a probe that can be run without touching the robot**: the
same engine-side call at tonight's real prompt size, with the 9 tool specs, at
priority 0.

---

### Three different anchors are all called "first audio"

The in-tree statement of the split is `docs/results/28-qwen-single-box.md:1994-1997`.
They are three columns, never one:

1. **eos → first audio PLAYED** on the robot — results 09 only (`09:1934`), and it
   carries ≤500 ms of the Pi sampler's slack (`10:2028`).
2. **eos → first audio SENT** — results 10, 11, 12, 13, 14, 15, 19, 21, 26, 28 Part E,
   and tonight's rows 18–22. **This is the comparison column.**
3. **Synthesis-side `send → first chunk`** — the 560–600 ms family (`28:1043`,
   `28:1980`, `29:330`). It is a TTS measurement, not a turn measurement.

`docs/results/28-qwen-single-box.md:1957`: *"Read the anchor before reading the
number. Two rows here look like the same measurement across three brains and are
not."*

## What must not be quoted from this file

* Results 21's **1.705 s** as a median (`21:1805`: one utterance, one clause, 1.2 s of
  audio — n=1).
* The driven row's `eos_to_first_heard_ms` (1.2–1.8 s). It is `attach → first_heard`
  wearing the wrong name (`marks.py:196-203`).
* `model_gateway.ttft_ms` pooled over `consumer=turn, session=reachy` without
  splitting the run's first call from its continuations. That pooling is what makes
  951 ms out of 1,463 ms.
* Row 11's **1.597 s** as anything Ryan ever experienced. It is a ten-turn harness.

## Nothing was committed, changed, restarted, or spoken to

Reads only. The ledger was opened `mode=ro` with ISO cutoffs; the 411 MB
`brain.log` was read with `tail -c` and `grep -a`; no turn was sent to `reachy` or
`reachy-iv`; nothing was started, stopped or restarted; the Pi was not contacted.

---

# Part B.0 — Rank 2's probe: the engine at tonight's real shape

Written 2026-09-18 22:29Z (gx10-1, UTC). No robot: nothing was sent to `reachy`
or `reachy-iv`, nothing was restarted, and the engine was shared with a live brain
throughout, so all three arms ran ten calls sequentially and never concurrently.

## The question

Part A left **1,463 ms** as the live TTFT of the *first call of a turn* (n=18,
`consumer=turn, session=reachy`, continuations at 337 ms held separate). Against it
stood **441 ms** measured engine-side at `41:1041` — but that probe used a filler
prompt, **no tool specs**, priority 1 and 13.2k tokens. The two numbers describe
different calls, so the gap between them was not yet a finding. Either the real
shape costs a second, or something outside the engine does.

## The three arms

| arm | n | population | p50 | span |
|---|---|---|---|---|
| 1 — engine direct on `:18300`, real shape, quiet | 10 | first call, priority 0 | **558 ms** | 519–580 |
| 2 — the same call via `ModelGateway.stream_turn` | 10 | bench session `bench-46-gx10-1` | **552 ms** | 508–574 |
| **gateway's own code** | — | both terms measured, not inferred | **−6 ms** | noise |
| 3 — the engine's own TTFT | 10 | `vllm:time_to_first_token_seconds`, delta | 541 ms mean | all 10 in `(0.5, 0.75]` |
| *beside:* live first call | 18 | Ryan's turns tonight | 1,463 ms | — |
| *beside:* `41:1041` | 10 | filler, no tools, priority 1, 13.2k | 441 ms | 414–472 |

Arm 3 is **exposed, not synthesised**. The count delta was exactly 10.0 on both
arms, and `num_requests_running` went 1→0 with `waiting` 0→0, so no other request
landed inside either window.

## Arm 1 really was the live shape

Built with the brain's own `ContextAssembler` at `block=800`. Bootstrap sealed at
**11,200 tokens, byte-identical to the live seal** (`brain.log` 21:59:07,
*"bootstrap sealed at 11200, the prelude owns the 800"*), stable region 17,608
tokens — inside tonight's observed 16,010–20,814. The **nine real tool specs** came
from the real registry (`brain/src/brain/tools/families.py:94`, with `rest` added at
`brain/src/brain/app.py:1456`): `camera, deep_think, enrol_face, mark_moment,
note_curiosity, remember_fact, rest, web_fetch, web_search`. The body is
`gateway._body` (`brain/src/brain/gateway/gateway.py:1019-1064`) carrying
`_burst_request`'s values (`brain/src/brain/turn/engine.py:3017-3040`): priority 0,
`enable_thinking: false`, `thinking_token_budget: 21`, `max_tokens: 512`, no
temperature, no `tool_choice`. Ten different tails, so the tail was uncached per
call exactly as it is live.

## What arm 1 does NOT reproduce

Stated so that no one reads it as a full exoneration of the engine:

1. **No contention.** The engine was idle. This is the whole of the residual.
2. Tokens 11,200→17,608 are **synthetic** — the bootstrap matches live byte-for-byte,
   the history above it does not.
3. **Cold cost was 9.495 s** (arm 1's discarded warm-up, uncached 17.6k). A live turn
   after a history reseal pays part of that; this population contains no such turn.
4. Arm 2 is a **fresh `ModelGateway` in a fresh process** — not the brain's event
   loop, GIL or httpx pool. Driving `/robot` was deliberately refused: `chat.send`
   aborts in-flight Tier A work process-wide (`engine.py:728-741`) and writes
   `state.rest` (`gates.py:817-824`), with Ryan present.
5. No recall, gates, assembly or STT handoff (results 28 E.1: recall alone is 14–42 ms).
6. **One prompt size** (17.65k), not the 16,010–20,814 span; no images; first call
   only, no `continue_final_message`.
7. The probe aborts at the first delta, so it adds no decode load of its own.

## The verdict the numbers chose

The branch was agreed before the measurement: near 0.44 → the gateway path and
contention; near 1.4 → the engine at this shape is the floor.

**It read 558 ms. The engine at tonight's real shape is not the floor, and prompt
shape is not the next read.** And because arm 2 measured *both* terms, the gateway's
own code is exonerated at **−6 ms** — it joins STT (+2 ms) and TTS (~0).

**~905 ms of the 1,463 ms is now unattributed to any component that has been
measured.** The standing hypothesis is contention.

## A corroboration withdrawn before it was published

The probe offered the engine's **lifetime** TTFT histogram as support ("n=271, mean
1.221 s, 113 of 271 above 1.0 s"). Recomputed from the live read at 22:27Z: the
histogram stands at n=292 / sum 342.12, and 292−271 is exactly the probe's own 21
calls, so backing them out gives mean ≈**1.19 s** and **128**/271 above 1.0 s — not
113.

The arithmetic is the lesser problem. **That histogram pools `turn`, ambient and
nightly into a single series**, which is the exact shape of the four grouping errors
this task has already corrected. It cannot distinguish "the same shape under load"
from "a different shape entirely," so it is not corroboration and does not appear in
the table above.

**Contention remains a hypothesis, not a finding.** Part E's first half tests it
against the ledger: the split by what was in flight at submit, the idle counter-example that
would falsify it, and whether the ambient yield's hold really opens at the first
token rather than at the turn's submission.

## What must not be quoted from Part B.0

* **558 ms as "the TTFT Ryan would get."** It is a quiet engine. The live number is
  still 1,463 ms and nothing here has changed it.
* **The −6 ms as "the gateway is fast."** It is the gateway's *code* on a bench
  session in a fresh process; the brain's event loop is not in this measurement.
* **The engine's lifetime histogram**, for the reason above.

Raw and scripts: `bench/46/gx10-1/` (`make_prompt.py`, `probe.py`, `arm2.py`,
`arm1.json`, `arm2.json`, `prompt.json`, `tools.json`), 272 KB total.

---

# Amendment to Part B.0: 558 ms was never a floor

Written 2026-09-18 23:01Z. Part B.0 reported the probe at "≈30 uncached tokens"
and treated 558 ms as the engine's floor at the real shape. **Both are wrong.**

Re-measured on the same byte-identical 17,608-token prefix: `prompt 19,761,
hits 19,200`, **uncached 560–562, TTFT 486–509 ms (n=4)**. The "≈30" was INFERRED
from the prompt's construction and is wrong by ~19×. The sweep's fit puts 561
uncached at ~536 ms, so **the probe sat on the same line as everything else** —
it was never a floor and never a mystery. Part B.0's table stands as measured;
its interpretation does not.

# Part B.1 — the uncached sweep: what actually drives TTFT

Fixed prefix held byte-identical across all 36 calls; volatile region novel from
its first token every call; same nine tool specs, `_burst_request` body,
priority 0, stream closed at the first delta, sequential with 1 s gaps. Seven
rounds × five points, **point order reshuffled every round so drift could not
masquerade as slope.**

**Uncached was verified, not assumed**: `vllm:prefix_cache_queries_total` and
`..._hits_total` snapshotted immediately before and after each call
(`uncached = Δqueries − Δhits`), every row gated on `Δqueries == prompt_tokens`
— **35/35 clean**, `num_requests_running/waiting` 0 at every snapshot — and
cross-read once against `usage.prompt_tokens_details.cached_tokens` (both said
14,400). **Block size 800 confirmed empirically**: cached only ever lands on
13,600 / 14,400 / 19,200.

| target | n | uncached achieved | median TTFT | span |
|---|---|---|---|---|
| 30 | 7 | 65–69 (30 unreachable) | **243 ms** | 226–247 |
| 400 | 7 | 399–402 | **443 ms** | 418–451 |
| 800 | 7 | 800–802 | **666 ms** | 618–1091 |
| 1200 | 7 | 1199–1202 | **997 ms** | 963–1001 |
| 1600 | 7 | 1599–1603 | **1023 ms** | 982–1336 |

**Fit, all rows (n=35): `TTFT_ms = 220 + 0.586 × uncached`, r = 0.957.** Point
medians: `230 + 0.546 × uncached`, r = 0.978.

**The slope is 0.586, not the 0.9 previously quoted.** At 1,100 uncached that
predicts ~830 ms, not ~1.4 s. **So uncached tokens are the dominant term on a
~230 ms floor, not the whole of the 1,463 ms.** 1200→1600 is nearly flat
(+26 ms/400 tok) with a bimodal span: the slope is honest over 65–1200 and is
not extrapolated above it.

# Part F — where the cache actually breaks

**The prompt is stored nowhere.** It exists only in `TurnRequest.messages`
(`turn/engine.py:3062`); no table holds it. It is also **not fully
reconstructable**: `state.history.summary.reachy` keeps **one** summary, so every
earlier turn's block is overwritten. What was used instead is `cached_tokens`,
which **is the first differing token, recorded rather than inferred**.

| region | behaviour |
|---|---|
| tool specs + bootstrap, sealed ≈12,000 | **unchanged**, cached 12/12 |
| daily prelude | re-rendered once a day at 04:00; not in tonight's span |
| history — transcript lines | **appended** (proved on real bytes: one region is a strict 10,496-byte prefix of the next) |
| history — the fold/summary block | **re-rendered**; each fold resets `cached_tokens` to 13,600 |
| tail (Now/Room/Self/recall/user) | re-rendered every turn by construction |

**The first differing byte falls in the history region on 12 of 12 first calls** —
never in the bootstrap, prelude or tool specs. **The history region is NOT
rebuilt every turn**: `cached_tokens` reaches 20,800.

Tokens after the first differing byte, first calls: 766 / 775 / 812 / 880 /
1,081 / 1,086 / 1,612 / 1,621 / 1,769 / 1,879 / 1,886 / 1,944 — **n=12, p50
1,349**. TTFT on those: n=11, p50 1,337 ms.

**Control, never pooled:** continuations (burst ≥ 2), n=35, uncached 11–472,
p50 149, **whole blocks missed = 0 on all 35**, TTFT p50 334 ms.

**The split:**
* **appending alone** — the open partial block, irreducible: n=12, **p50 280
  tokens ≈ 250 ms**;
* **whole blocks re-prefilled**: missed blocks `[0,0,1,1,1,1,2,2,2,2,2,2]`,
  **mean 1,067 tokens ≈ 960 ms**.

**~960 ms per first call is the prize, and it is the 1,463 → 337 ms gap.**

# Part G — the alignment defect, confirmed on the live path

**The wrong line is `brain/src/brain/context/tokenizer.py:151`.** `_body()`
(`:113-126`) attaches rendered tools to **every** body it builds, including the
calibration probe; the plain comparand at `:152` has none. `_calibrate()`'s
difference (`:159`) therefore swallows the tool block, and `count()` (`:173`)
subtracts it from every real count. `Brain.prefix_token_counter` (`app.py:2426`)
is **correct**; the fault is one level below it.

Measured, n=4 sequential `/tokenize` calls: system-only+tools **400**; chat+empty
user+tools **2,116**; bare prompt **10**; chat+empty user without tools **20**.
`_calibrate()` returns **2,106** where the true wrapper cost is **10**. **Every
count is 2,096 low.**

**The fallback is live, not theoretical**: `brain.log:6505571`, `POST /tokenize
400` at 21:59:06,351 inside the startup alignment, 20+ since, reproduced
directly (`400 {"message":"No user query found in messages."}`).

**The 11,200 / 12,000 discrepancy resolves and is not the offset**: 11,200 is the
bootstrap sub-seal, 12,000 the full stable prefix (11,200 + one 800 block the
prelude owns). Both are counted numbers, so **both are 2,096 low**. True live
seal **14,096**; `14,096 mod 800 = 496`. The seal lands **496 tokens past** the
13,600 boundary.

**Live cost: 496 of the 1,084 uncached p50 (45.8 %) is this defect** — stable
prefix stranded in a partial block that can never repeat — **≈291 ms on every
first call.** `SessionHistory.seal` uses the same counter (`app.py:2148`), so
that seal carries the identical offset: one root cause, not two.

Residual, ≤ a handful of tokens and not changing the verdict: the counter uses
`add_special_tokens=False`/`add_generation_prompt=False`; the live turn does not.

# Part H — the warm does not diverge; it is evicted

Both paths call **the same `Assembler.build` on the same assembler instance**
(`context/assembly.py:569`) — warm at `app.py:2058`, turn at
`turn/engine.py:3065`. Every field that can differ lands in the **tail**
(`now` is minute-granular, `recall`, `speaker`, `system_context` appended after
the warmed region). **No field can differ inside the warmed region for a normal
voice turn.** The one exception: a `read_only` turn renders a subset of tools
and would diverge at the top.

**Divergence versus eviction is settled as eviction.** The earlier "6 of 12" came
from a pooled population: **30 of 34 first calls carry no usage at all** (the
paced path cuts request 1 before its usage chunk, `engine.py:2502-2512`), and the
small values elsewhere were burst-2 continuations, which cache off burst 1's own
prefill and say nothing about the warm. True first calls with usage, n=6, against
the preceding warm's sealed region end: **5 of 6 land exactly at region end**; the
one loss (21:44:13) sits inside the 21:43–21:57Z sweep window. **A byte
divergence is deterministic and cannot be 1-in-6.** INFERRED: eviction.

**The warm does pre-pay — about one 800-token block**, not a full first call. Its
own tail (769–778 tokens) is wasted by design.

# Part I — the fold budget is an artefact

**The trigger is a block count**: `at_ceiling = sealed_blocks >= max_blocks`
(`context/history.py:1029-1030`). Under `per_turn` one terminal turn is one
block, so it fires **every 8 terminal turns**. `DEFAULT_MAX_BLOCKS = 8`
(`history.py:465`), and its docstring states the arithmetic it came from:
*"8 × 1,568 = 12,544 tokens of region … against Tier A's max_model_len of
65,536."*

**Both of those numbers are now wrong.** `BRAIN_PREFIX_BLOCK` is **800** (since
2026-09-11; it was 256 at task 28), and the engine reports **`max_model_len =
131072`** — read from `:18300/v1/models`, not from config. The region ceiling is
**8 × 800 = 6,400 tokens, 51 % of what the constant was meant to express, while
the engine ceiling it was sized against doubled.** The sealed prompt at the
ceiling is 18,400 = **14 % of the served context**. `deploy/tier-a-vllm.service`
describes a *different* engine (port 8000, `--max-model-len 65536`); the live one
is the container behind 18300, and reading the unit file gives the old ceiling.

**The 2,096 under-report does NOT bias this threshold.** `seal()` computes
`region_tokens = aligned.tokens_after − base_tokens` (`history.py:1572-1574`) — a
**difference of two counts from the same counter**, so the offset cancels and
`blocks = region_tokens // block` is unbiased. An earlier claim in this session
that correcting the counter would make folds more frequent is **withdrawn**: it
reasoned from "every count is low" to "every threshold is off" without checking
whether the threshold reads a count or a difference.

**Both sides costed:**
* **Folding**: 1 fold per **7.9 terminal turns** (median 7, n=95, `reachy`,
  09-12..18), 96 folds in 7 days; each followed by a next first call at up to
  1,886 uncached / **2,118 ms**, plus the summary call itself — **7.3–11.7 s of
  Tier A**, six times today.
* **Not folding**: tier-A `turn` calls, n=38, uncached ≤400, cached
  13,600–20,800: **`ttft = 403 − 0.0034 × cached`, 95 % CI [−0.029, +0.022]
  ms/token, R² 0.002.** +1,000 cached tokens costs **−3 ms**, bounded above at
  +22 ms. Same shape independently on `warm` (n=49). **Cached length is free
  inside the measured range**; above 20,800 is INFERRED.
* **What folding buys that is not latency**: the summary is the session's
  persisted memory (`state.history.summary.<session>`, adopted at restart), it
  carries the register that fixed the Part F.0 collapse, and its deadline and
  decode scale with the fraction folded.

**A fold already coincides with the seal.** `app.py:3006-3010` runs
`install_summary` then `reseal_history(throttle=False)`, which pads to an 800
boundary and re-warms. **The obstacle is retention, not shape**: at 58–101 s the
next turn is nearly free (149–766 uncached); at 757 s it was not (1,886).

## The structural fact that governs every option

**Prefix caching is positional.** A fold replaces older turns with a shorter
summary, so **every byte above the fold point moves to a new absolute address,
and a block at a new address misses whatever its content.** That is why
`cached_tokens` resets to 13,600 rather than to the summary's end. Sealing the
summary at a boundary does not keep the recent turns cached — they shift too.
The levers are therefore **fold less often** and **pre-pay the fold between
turns**, not "seal it better".

## What must not be quoted from Parts B.1 to I

* **0.586 ms/token above 1,200 uncached.** The fit is honest over 65–1,200.
* **"Cached length is free" outside 13,600–20,800 cached.** Above that is INFERRED.
* **The 496-token overhang as two defects.** The prefix seal and the history seal
  share one counter and one root cause.
* **Eviction as established.** Part H's 1-in-6 rules out byte divergence; that the
  loss was eviction is INFERRED from its coincidence with the sweep window.

# Part J — sizing the fold budget against capacity, not intuition

**Free-cached-length survives past 20,800 as a measurement.** Four sequential
calls on one 29,997-token prompt, `:18300`, 2026-09-18 23:03Z: cold 13,649 ms at
0 cached; then **warm ×3 at 29,600 cached — 377.0 / 380.9 / 376.1 ms (n=3, span
4.8 ms)**. That is **8,800 tokens above the fit's measured edge**, and the mean
(378 ms) is *below* the 403 ms seen at 13,600–20,800. Cached length costs
**−0.0028 ms/token** across the extension: still zero, still not positive. Task
14 Part E's 45 ms per held block does **not** reappear at 800-token blocks.

Two by-products. Cold prefill ran **0.448 ms/uncached token**, not 0.586 — **the
fit over-predicts by 23 % at 30k, so every fold cost below is conservative.** And
all three warm calls cached exactly **37 × 800**, so `BRAIN_PREFIX_BLOCK=800` is
aligned to this engine's caching unit and each added block caches whole.

| blocks | region | prompt | % pool | fold prefill (fit/meas) | folds/7d |
|---|---|---|---|---|---|
| 8 (today) | 6,400 | 20,496 | 5.7 % | 2.1 / 1.7 s | 96 |
| **16** | **12,800** | **26,896** | **7.5 %** | 3.5 / 2.7 s | **48** |
| 24 | 19,200 | 33,296 | 9.3 % | 5.4 / 4.2 s | 32 |
| 32 | 25,600 | 39,696 | 11.1 % | 7.3 / 5.6 s | 24 |

**KV capacity is not the binding constraint at any candidate.** Pool 359,122
tokens; over 15.3 h / 239 requests, **0 preemptions, 0 capacity-waits**, 89.6 %
prefix-hit. The pool figure is a **single instrument** —
`kv_cache_max_concurrency` is 359,122/131,072, the same input, so it is not
corroboration. Concurrent working set INFERRED at ~42k (12 %).

**It stops being obviously safe at 24, and the reason is measurement coverage,
not capacity**: 33,296 sits 3,700 tokens past the 29,600 probe; 32 is 34 % past.

**A bigger fold is not a wash.** Output is invariant
(`DEFAULT_SUMMARY_LINES=10`, `max_tokens=256`) and decode dominates the 7.3–11.7 s;
only prefill scales. 8→16 adds **+1.4 s measured** to a call that runs half as
often, so **amortized fold cost falls 122 → 61 ms per turn**.
`summary_deadline_s` moves 65.2 → 66.6 s. `SUMMARY_INPUT_CHARS=60,000` does not
bind.

# Part K — the design

Three changes, independent, in this order. Each names what it is worth from Part
F's split.

**(1) The counter fix — `context/tokenizer.py:151`.** The calibration probe must
be compared against a like body: either drop the tools from the probe at `:151`
or add them to the comparand at `:152`, so `_calibrate()` returns the true
wrapper cost (**10**, measured) rather than 2,106. **Worth 496 tokens on every
first call ≈ 291 ms** — the stable prefix currently stranded past the 13,600
boundary. It carries an **audit of every absolute reader of `count()`**: the fold
threshold is exempt (it reads a *difference*, so the offset cancels —
`history.py:1572-1574`), but any consumer comparing a count against a fixed
budget has been running 2,096 tokens loose and must be re-based. **This is the
smallest, most certain change and it lands first.**

**(2) The fold budget — `BRAIN_HISTORY_MAX_BLOCKS` 8 → 16.** Restores the
**12,544 tokens the constant's own docstring says it meant**, at the block size
now in force. Halves folds (96 → 48 per week), moves the prompt to 7.5 % of the
pool, and costs +1.4 s on a summary call that fires half as often — **amortized
fold cost 122 → 61 ms per turn**. It does not make a first call cheaper; it
**halves how often a first call pays the ~960 ms**, and halves the frequency of
the 2,118 ms tail. Config only, no code. **Not 24: it buys half again as much
while moving the prompt past where cached-free is measured.**

**(3) Durability — the warm on a cold prefix, not on a timer.** The fold's shape
is already right: `app.py:3006-3010` re-seals to a boundary and re-warms. The
loss is **retention** — at 58–101 s the next turn is nearly free, at 757 s it is
not — and Part H rules out byte divergence (5 of 6 land exactly at the warm's
region end; a divergence is deterministic and cannot be 1-in-6). The lever is
therefore the warm firing **when the engine's own counters say the prefix has
gone cold while a voice session is open**, rather than only on the fold. At the
fit's floor that costs ~220 ms of engine time when nothing is uncached. **This is
Ryan's own request** — *"proactively keep the cache warm and updated with
changes, so that actual speech never has a cache miss"* — and it is the only one
of the three that needs an instrument before it can be measured.

**The two instruments (3) requires, which are worth having regardless:**
* **A hash of the rendered system message logged on both paths.** It is the only
  thing that settles byte equality *directly* rather than through
  `cached_tokens`, and it would have answered Part H in one line instead of six
  readings.
* **Usage on burst 1.** **30 of 34 first calls report none** (`engine.py:2502-2512`
  cuts request 1 before its usage chunk), so the ledger is blind on the
  population Ryan actually feels. Every cache number in this task rests on the
  minority of rows that happen to survive.

**What the design does not claim.** (1) and (2) together do not make a first call
equal to a continuation. The irreducible open partial block is **~280 tokens ≈
250 ms**, and the ~230 ms floor is below that. The honest target is a first call
near **700–800 ms**, not 337 ms.

# Part L — the build, the restart, and the first call after it

**Restart taken 2026-09-18 23:29:37Z**, announced to planning before it was taken.
`brain.service`, commit `ed7a144` (pushed as `b0d910b`). Gate read in one call
with the tree: last reply's first token 22:42:20Z, 46 minutes clear, tree clean.

## The counter fix verified on its own output

Old startup line: `prefix 10923 -> 12000 tokens (+1077 padding); bootstrap sealed
at 11200`. New: **`prefix 13019 -> 14400 tokens (+1381 padding); bootstrap sealed
at 13600`**. **10,923 + 2,096 = 13,019 exactly** — the same bootstrap content,
counted with the tool block no longer subtracted.

**The seal has moved onto a boundary**: a true 14,096 (496 past 13,600) became
**14,400, and 14,400 mod 800 = 0.** `/health` now reports `prefix_tokens 14400`,
truthful for the first time since task 28; `max_blocks 16` from the live env.

## Both instruments are writing

`prefix_warm.system_sha` appears on `/health`, and the ledger's `system_sha` is
on every gateway row. **Instrument A works as designed and as bounded**: the
00:39:45Z first call carries `prompt_tokens 16300` where every aborted first call
before tonight carried NULL — and `cached_tokens` is **null**, exactly as
predicted, because `prompt_tokens_details` is not honoured before the terminal
chunk and the paced path cuts request 1 first.

A turn's first and second call share one `system_sha` (`b1b5425ea4cfb602`),
which is the invariant the instrument exists to assert.

## The first call after the restart — and it is worse

**n=1. One turn, 00:39:45Z, 70 minutes after the restart and after 70 minutes of
silence.**

| row | ttft | prompt | cached | uncached |
|---|---|---|---|---|
| **burst 1 (first call)** | **2,813 ms** | 16,300 | null | not computable |
| burst 2 (continuation) | 501 ms | 16,320 | 16,000 | 320 |

**2,813 ms against tonight's 1,463 ms baseline. This is not an improvement, and
n=1 does not let it be explained away.** Two ambient calls overlapped it —
`mind.predict` at 00:39:45 and `appraiser` at 00:39:46 — which Part I costed at
450–550 ms, and that does not close a 1,350 ms gap.

**The mechanism this exposes, which Part J did not test and Part K did not
state.** Part J measured that *cached* length is free. It did **not** measure what
a larger region costs when it is **not** cached. After 70 minutes idle the history
region is evicted (Part I already saw the warm's gain decay by 757 s), and
**a larger `max_blocks` means more region to re-prefill when that happens.**
Reconstructing: at 0.586 ms/token, 2,813 ms implies roughly 3,500 uncached
tokens, against the ~12,800 the seal now holds — consistent with a largely cold
history region and not with contention alone.

**CORRECTION, 2026-09-19 01:12Z, before this was quoted anywhere.** The
paragraph above attributed the 2,813 ms to change (2), and **that attribution is
wrong.** `prompt_tokens 16,300` against a **14,400-token seal** is a volatile
region of **1,900 tokens** — under the old 6,400 ceiling and the new 12,800
alike. **The fold budget could not have touched that call**, and the ~3,500
uncached is most of the **stable prefix** plus the region, not a bloated region.

What went cold in 70 minutes of silence was **the stable prefix itself**, evicted
by the other consumers sharing this engine's KV pool. That is the case item (3)
exists for, and the row is the clearest evidence for it rather than evidence
against (2).

The shape of this error is worth recording because it is not the one this task
kept making. The other five were numbers credited to the wrong cause by
**pooling**. This one credited a regression to my own change by **not doing a
subtraction whose two operands were already on the row** — self-suspicion is not
a substitute for arithmetic, and it produced a false positive as surely as
pooling produced false negatives.

**What is not yet known**, and what the next turns decide: whether a warm session
(turns minutes apart, not 70) now reads at or below 1,463 ms. **The single cold
call cannot answer that, and it is not evidence that the change failed** — it is
evidence that the change has a second edge nobody measured.

## What must not be quoted from Part L

* **2,813 ms as "the fix made it worse."** n=1, cold, contended.
* **2,813 ms as "an outlier."** It is one observation and the only one there is.
* **The reconstructed ~3,500 uncached** — INFERRED from the slope, not measured;
  `cached_tokens` is null on that row by design.

# Part M — the periodic prefix warm (item 3)

Built 2026-09-19 01:12Z. **The 00:39:45Z row is what ordered it**: 70 minutes of
silence, a ~1,900-token region, and a stable prefix that had been evicted by the
other consumers on this engine. Part I had already measured the decay — a warm's
gain **intact at 101 s, gone by 757 s** (n=2 pairs, one box, one prefix).

**`brain/src/brain/context/warm_loop.py`** (new) — `PeriodicWarm`, calling
`Brain.warm_prefix`, **not a second warm path**. Fires only when all hold:

1. **A voice session is open**, from `IngestRegistry.open_mics()` on the process
   singleton `INGEST` — the object `/health.voice.mic_ingest` is a snapshot *of*,
   armed in `VoiceSession.__init__` and closed in its teardown, so it cannot
   outlive a socket.

   **The first form of this guard was wrong and shipped — see Part N.** It
   counted only open counters with `bytes_ > 0`, which excluded the Pi's
   per-reply sockets correctly and **also excluded a microphone that had not yet
   been spoken into**, so the loop held for the entire window it exists to cover.
   The guard now presumes a socket is a microphone from the instant it opens and
   strikes it off only on proof.
2. **No run in flight** — `RunEngine.active_run_id`/`queued_run_id`, **failing
   closed**: a registry that cannot be read counts as busy.
3. **`BRAIN_PREFIX_WARM_PERIOD_S` seconds since a warm of any kind** (default
   **120.0**, from Part I's two points; `0` disables the loop and leaves every
   other warm untouched). Guards are re-asked every `TICK_S = 5 s`, so the rule
   cannot round 120 up to 240.

**Why it cannot delay a turn's first token** — four structures, three
pre-existing, which is why the module reuses `warm_prefix`: it is not issued
while a run is live; `WARM_PRIORITY=1` + `consumer=warm` puts it in
`ModelGateway._ambient`, which `RunEngine.submit` aborts the instant a voice turn
is admitted (task 14 F.6 measured that abort at TTFT p50 **3,017 → 571 ms**);
`_defer_warm` and the gateway's `ambient_hold` refuse it while a reply's audio
streams; and both units run `--scheduling-policy priority` with every
person-facing call at `priority=0`. **Residual, stated rather than hidden**: a
turn admitted during this call's own prefill pays `max_tokens=8` of decode on a
prompt it was about to send anyway.

**The warm is also the probe, which is what earns it.** New keys in
`row_keys.py`: `WARM_PERIODIC`, `WARM_CACHE_QUERIES`, `WARM_CACHE_HITS`,
`WARM_UNCACHED` (= queries_delta − hits_delta), and `WARM_UNCACHED_CLEAN` — the
sweep's own guard (`queries_delta == prompt_tokens`), with a shared window
**flagged, not dropped**. Terminal `prompt_tokens`/`cached_tokens` were already
on the row, and a warm **completes**, so both are available where an aborted
first call has none.

**So eviction becomes measured rather than inferred** — every "the warm decayed"
claim in this task has been an inference, and this is the instrument that ends
that. It also partly covers instrument A's bound: `cached_tokens` still cannot be
read on the call Ryan feels, but it can now be read every 120 s on the same
prefix.

## Tests, and why the before-run was strengthened

After: `tests/test_prefix_warm_periodic.py` **11 passed**; with neighbours
(`test_prefix_warm.py`, `rules/test_row_keys.py`, `rules/test_mic_ingest.py`,
`test_import_smoke.py`) **254 passed**.

Before, against a `git archive HEAD` export of `d68ab28`: `ModuleNotFoundError`,
0 collected. **A collection error is weak evidence that a test tests anything**,
so five mutants were run in a scratch copy, each deleting exactly one thing:
**5/5 caught, each by its own named test** — the three guards, the probe, and the
`_warm_last_at` stamp the interval guard reads. Each test carries its positive
control in the same function, so none can pass against a loop that never warms.

## What must not be quoted from Part M

* **120 s as a measured interval.** It is the midpoint of two points (101 s good,
  757 s gone), n=2, one box, one prefix. It is a starting value the instrument is
  built to move.
* **"The warm cannot cost anything."** It cannot delay a first token; it does
  spend engine time, and on a cold prefix that spend is the whole point.

# Part N — the guard that held during the window it was built for

Item (3) shipped at 01:14:03Z and **fired zero times.** `/health` at 01:19:48Z:
socket open **341 s**, `bytes 0`, `frames 0`, the loop at **69 ticks, 0 warms,
68 holds**, `last_hold "no voice session"`.

**The defect.** `open_mics()` returned `sum(1 for c in self._open if c.bytes_)` —
open counters that had **already taken a byte**. The exclusion was there for a
real reason: the Pi opens one socket per *reply* as well as the microphone's, and
those never take a byte, so `len(self._open)` would warm constantly. But `bytes_`
is cumulative and starts at zero, so **between a socket opening and its first
audio the guard reads zero.**

**That window is the case that ordered item (3).** The brain restarted 23:29:37Z,
a fresh counter started at zero, and Ryan's 00:39:45Z utterance was its first
audio — **`open_mics()` was 0 for all 70 minutes, and the warm would not have
fired once.** The instrument would not have prevented the 2,813 ms call that
motivated it.

## There is no structural signal at open time — checked, not assumed

Three independent confirmations, which is why the fix is shaped as it is:

* **Contract 1 has no hello, no version negotiation, no configuration message** —
  "the first thing either side sends is payload".
* **The Pi builds both sockets' URLs from one function**: `_realtime_url()` in
  `~/Repos/RRRobot/robot/src/rrrobot/voice/cortex_client.py:71`, called at `:123`
  for the microphone and `:301` for every reply socket — identical URL and
  headers. The `drive/speak/driven_ok/vad` values on the log line are the
  **brain's own defaults**, present on both. (RRRobot is read-only; cited only.)
* **`VoiceSession.start` already says so** (`session.py:655`, task 10 A.2): *"There
  is no role signal to pre-open on … The role is only knowable from the first
  payload."*

## The fix: presumption, then falsification

A socket **is a microphone from the instant it opens**, and is struck off only by
a `tts` request (contract 4.2) on a socket that has never carried an audio frame.
`MicIngest.is_mic()` = `frames > 0 or tts_requests == 0` — **`frames`, not
`bytes_`**, so 20 ms of keepalive zeros still counts as audio.
`CortexTtsSession._ensure_open` sends its `tts` in the same block as its
`connect`, so a reply socket falsifies the presumption **one loopback RTT after
opening**. `session.py`'s `on_tts` calls `note_tts()` as its **first statement**,
above the refusal paths.

**Residual, stated rather than hidden**: that one RTT, during which a reply is
being produced anyway and the no-run-in-flight guard covers it.

`/health` now reports `tts_requests` and `mic` per socket and `open_mics` on the
registry, so it can finally say **which kind** an open byteless socket is — the
thing that made this defect invisible from outside the process.

## Why five mutants missed it

The original build ran five mutants, each deleting one thing: **5/5 caught, each
by its own named test.** Every guard demonstrably existed and was individually
asserted. **The bug was in the composition**, where one guard reads a counter
that is structurally zero at the start of a session — and a test per guard cannot
see that, because each mutant only removes one guard from a harness that hands it
the state it wants.

**The rule: agreement among tests that each build their own favourable state is
not coverage. Test the sequence, not the predicates.** The evidence is this
defect surviving 5/5 mutant detection and 11 passing tests.

**And the existing negative test encoded the defect**: it opened a socket with no
bytes and asserted *not a mic*. It now opens a **reply** socket (a `tts`, no
audio), with a comment saying why.

## The test that catches it

A sequence test walking **840 real ticks over the night's own 70 minutes** with a
real `VoiceSession` and zero audio: **35 warms, `HELD_NO_VOICE` absent.** The
same walk under the shipped predicate gives **0 warms and 840 holds**.

Before (shipped predicate restored in memory, nothing reverted on the live disk):
3 failed, 11 passed, the sequence test reporting *"the voice guard held during
the window it exists to cover: {'no voice session': 840}"*. After: **44 passed
across the three suites** (`test_prefix_warm_periodic.py` holds **14** of them,
not 44 — the larger figure is the run, not the file).

## What must not be quoted from Part N

* **"The periodic warm was tested."** It was, eleven ways, and it did not work.
  Only the sequence test distinguished the two.
* **The one-RTT residual as zero.** It is small and it is not nothing.

# Part O — the probe made durable, and a prize retired

## Five declared keys that were never written

`row_keys.py` declared `WARM_PERIODIC`, `WARM_CACHE_QUERIES`, `WARM_CACHE_HITS`,
`WARM_UNCACHED`, `WARM_UNCACHED_CLEAN`, and **none of them reached the ledger
row.** The values went only to `/health.prefix_warm_periodic.last`, which keeps a
**single** entry. Verified by pulling the row for the 01:28:57Z warm: its keys are
`cached_tokens, completion_tokens, deadline_s, error, error_message,
finish_reason, method, prefix_id, priority, prompt_tokens, reasoning_tokens,
system_sha, tags, tier, total_ms, ts, ttft_ms` — and nothing else.

**This is the fault family the task exists to close**, and it survived the build,
five mutants, a review and a confirmation line quoted to the planning session off
the dashboard. The number was real; the instrument was not durable.

**Why the writer could not have worked**: the gateway writes the warm's ledger row
in `stream_turn`'s `finally`, **before `warm_prefix` gets control back** — so
annotating the returned dict could never have reached it. The fix is a row-time
hook: `_Header.ledger_extra` (a mapping, or a `provider(row) -> Mapping` resolved
at row time), `LedgerRow.extra` merged **top-level** in `as_dict()` so a reader
can ask `json_extract(json,'$.uncached')` rather than digging in `tags`, and a key
colliding with a declared column is dropped.

Two guards worth naming: the row-time scrape uses a **0.5 s** timeout, and it does
**no I/O at all when `row.error` is set** — an aborted warm is exactly the moment
Ryan started speaking, and that is the loop serving the microphone rather than
measuring itself.

**The fold's re-warm and the startup warm carry the probe too**, cheaply: every
warm is one `warm_prefix` call. And **`WARM_PERIODIC` is a boolean on every warm
row, not a sometimes-absent key** — on a ledger an absent key cannot be told from
a build that never wrote it, which is precisely how five keys came to be declared
and unwritten.

**The test reads the row back out of the store** — `store.query("ledger", …)` off
the SQLite file and `json.loads` of the column, never `warm_prefix`'s return
value, never the sink's argument, never `/health`. A test asserting on the
writer's return would have passed against this defect all night. Before, at
`1da8901`: **5 failed, 49 passed**, first failure `KeyError: 'periodic'` at the
read-back. After: **54 passed**, and 270 passed / 1 skipped with the gateway and
row-key suites.

## The 470 ms prize, retired

The warm's uncached decomposed as `963 = 800 + 163` and `987 = 800 + 187`, and one
whole 800-block missing two minutes after the previous warm suggested a
re-rendered block inside the stable region — which would have been **800 of
Ryan's 1,084 uncached p50, ~470 ms on every first call.**

**It is not that.** The series continued:

```
01:28:57  uncached 963 = 800 + 163   cached 15200
01:30:58  uncached 987 = 800 + 187   cached 15200
01:33     uncached 318               cached 17600
01:35     uncached 316               cached 17600
01:37     uncached 309               cached 17600
01:39     uncached 306               cached 17600
```

**The last four are the tail alone, zero whole blocks missed.** A re-rendered
block would miss **deterministically, every render**. This one missed twice and
stopped, while `cached` climbed 15,200 → 17,600 — **history still sealing after
the 01:27Z restart, then holding.** The 800 was settling, not a defect, and the
prize is retired rather than left in the task for someone to chase.

**What caught it was the six-point series**, which exists only because the loop
writes a per-warm journal line. `/health` keeps one `last`: it would have shown
~306 and nothing about the two anomalous warms, and the hypothesis would have been
**unfalsifiable from the dashboard**. The instrument that did not yet persist is
the one that retired a wrong hypothesis.

## What must not be quoted from Part O

* **The 800-block miss as a defect, OR the `963 = 800 + 163` decomposition as a
  mechanism.** Part Q establishes there was never a missing block at all: every
  warm's `cached_tokens` equals the contemporaneous seal **exactly**, so the 963
  has no 800 in it. The split I wrote was **an arithmetic coincidence presented as
  a decomposition** — 963 happens to be 800 + 163, and nothing in the system
  produced those two terms.
* **"The tail is ~975 tokens."** It is **291–318**. The 975 was a sum of the tail
  and that settling block — a number attributed to one term when it was two.
* **`/health.prefix_warm_periodic.last` as a series.** It is one entry.

# Part Q — the prize was never there, and the decomposition was a coincidence

The 470 ms prize rested on `963 = 800 + 163`: one whole cache block missing on a
warm two minutes after the last. **There was no missing block.**

`brain.context.history` writes a reseal row per seal carrying `prefix_tokens_after`
— the block-aligned system prefix. Against those rows, **every warm's
`cached_tokens` equals the contemporaneous seal exactly**:

| ts | reseal | seal after | warm `cached` | verdict |
|---|---|---|---|---|
| 01:26:51 | first, 0→2 | **15,200** | 14,400 at 01:26:53 | the just-added block had never been computed — cold once |
| — | — | 15,200 | **15,200** at 01:28:57 and 01:30:58 | **full seal hit, zero blocks missed** |
| 01:32:44 | grew, 2→3 | 16,800 | 15,200 / 16,800 | the same one-reseal-cold pattern, twice |
| 01:32:58 | grew, 3→4 | **17,600** | **17,600** ×6, 01:35→01:45 | uncached 306–318, n=6, span 10m03s |

**The base aligned prefix is 13,600, not the 14,400 I quoted** (15,200 = 13,600 +
2×800). So `963` decomposes a quantity that **has no 800 in it**: the whole
963/987 sat *above* the seal, as unsealed transcript plus directive plus tail, and
it shrank to ~310 because the 01:32 reseals absorbed ~650 tokens of unsealed
transcript into blocks 3 and 4 (INFERRED split; the reseal rows support it).

**The error to record: an arithmetic coincidence presented as a decomposition.**
963 is 800 + 163, and 800 is the block size, so the split looked like a mechanism.
Nothing in the system produced those two terms. A decomposition that *fits* is not
a decomposition that *happened* — and the check that distinguishes them is the one
not run: read the seal the cache was actually measured against.

## And the re-render hypothesis is refuted structurally, not merely by "it stopped"

* **`system_sha` is identical** across the 01:26:53, 01:28:57 and 01:30:58 warms
  (`816004abf1d75585`) — the hash covers tools plus the **whole** rendered system
  message, so **nothing inside it re-rendered.**
* **The relative-time strings cannot reach a sealed block.** `assembly.py:618-641`
  puts `room`, `now`, `self` and `recall` in `TailBlock`s rendered into the
  **user** message; only `system_context` reaches the system message. `ago()`
  (`blocks.py:191`), `_gist_line` and `_entity_line` are structurally confined to
  the tail. `prompt_tokens` varying 17,906–17,921 under one constant `sha` **is**
  that tail moving.

## Ryan's own first calls

74 of 254 tier-A `consumer=turn` rows since 2026-09-17 carry `cached_tokens`, and
**all 74 are exact multiples of 800.** Split by a >10 s gap (INFERRED proxy for a
first call, since the paced path nulls most true firsts): n=20, 17 above one
block, 3 tail-only — but the excess is **766–2,204 tokens, wildly variable**, each
tracing to a just-added seal block or a long idle (784 s / 1,497 s / 1,757 s /
14,417 s). **There is no single-block-miss population.** n is adequate to rule the
800 out and too small to characterise first calls otherwise.

## The two genuine miss classes

* **Reseal-cold** — deterministic, exactly one block, one call, then gone. Seen
  4× tonight, including on cue at the 01:47Z restart.
* **Idle eviction** — intermittent, correlated with the gap, seen at ≥784 s.

**Fix shape: none. The prize is retired.** The only remaining above-seal cost is
the ~310-token tail already queued for removal.

# Part R — Ryan's own turns after the four changes

Fourteen first calls, 01:50:12Z to 02:23:47Z, 2026-09-19. Population:
`source=model_gateway`, `tags.consumer=turn`, `tags.session=reachy`,
`tags.burst="1"`, `priority=0` — **per-call rows, never the `runs` table**, whose
row pairs the first call's `ttft_ms` with the last call's usage. Classed by the
gap from the previous first call: **`<2 min` / `2–10 min` / `>10 min`**.

| ts | ttft ms | uncached | gap s | class |
|---|---|---|---|---|
| 01:50:12 | 971 | — | 1034 | >10 min |
| 01:50:23 | 781 | 326 | 11 | <2 min |
| 01:50:30 | 708 | — | 7 | <2 min |
| 01:52:05 | 436 | — | 95 | <2 min |
| 01:52:13 | 624 | — | 8 | <2 min |
| 01:52:38 | 534 | — | 25 | <2 min |
| 01:52:57 | 438 | 323 | 19 | <2 min |
| 02:05:52 | 493 | 429 | 774 | >10 min |
| 02:06:22 | **3963** | — | 31 | <2 min |
| 02:22:26 | 418 | — | 963 | >10 min |
| 02:22:34 | 460 | 341 | 8 | <2 min |
| 02:22:54 | 460 | — | 21 | <2 min |
| 02:23:16 | 486 | — | 22 | <2 min |
| 02:23:47 | 465 | — | 31 | <2 min |

**Median 489 ms, n=14, against tonight's baseline of 1,463 ms (n=18).**

| class | n | median |
|---|---|---|
| `<2 min` | 11 | **486 ms** |
| `>10 min` | 3 | **493 ms** |

**The `>10 min` column is the result.** Those three followed **774 s, 963 s and
1,034 s of silence** — the class that produced **2,813 ms at 00:39:45Z**, after 70
minutes of silence, while the periodic warm was inert. They now read **418, 493,
971 ms**, and **the cold class is indistinguishable from the warm class** (493 vs
486). That is item (3) measured on Ryan's own turns, before and after, rather than
on a bench.

Uncached where the rows carry it: **326, 323, 429, 341** against the 1,084
baseline. The fit predicts `220 + 0.586 × 324 = 410 ms`; those rows read
**438–465 ms**.

**The uncached column is 4 of 14 and it is biased**, per Part R's own rule: a row
carries `cached_tokens` **iff `error is None`** (verified 9/9 and 0/35 over 44
first calls), and the calls that complete are the ones that **finish before the
first-clause abort** — short replies and tool calls. **Uncached medians off that
subset must never be quoted as "his first calls."**

**(2)'s verdict is NOT read here.** The silence classes are the right classing for
(3) and the wrong one for (2): the fold-frequency question needs turns **spanning
a fold**, and these do not. Held rather than declared.

## The 3,963 ms row, read rather than trimmed

02:06:22.875, `<2 min` class, 31 s after its predecessor, `prompt 22,796`,
`cached` null (aborted). **It has a specific account, and it is not the fix
misfiring.**

```
02:05:59.146  reseal  reachy      grew   blocks  9 -> 10   prefix 21,600 -> 22,400
02:06:16.778  reseal  reachy-iv   first  blocks  0 ->  1   prefix 14,400 -> 15,200
02:06:17.989  reseal  reachy-iv   grew   blocks  1 ->  2   prefix 15,200 -> 16,000
02:06:17.6    turn + warm         AmbientAborted (two rows)
02:06:21.895  warm    reachy-iv   ttft 3,728 ms  p 16,314  c 14,400  clean=FALSE
02:06:22.875  turn    reachy      ttft 3,963 ms  p 22,796  aborted
02:06:25.753  reseal  reachy      grew   blocks 10 -> 11   prefix 22,400 -> 23,200
```

**A second session — `reachy-iv` — woke and built its entire prefix from zero in
the six seconds before Ryan's turn**, resealing twice and prefilling ~16k tokens
of a *different* prefix, with two ambient calls aborted around it. Ryan's turn
arrived into that, on a seal that had itself grown one block 23 s earlier.

So: **reseal-cold plus a second session's cold prefix build.** Both are named, and
the `reachy-iv` warm's own row flags itself `clean=FALSE` — its `uncached` of
16,610 **exceeds its own `prompt_tokens` of 16,314**, which is arithmetically
impossible for one call and is exactly the shared-counter-window case the guard
exists to catch. The instrument declared its own reading untrustworthy.

**The failure mode this names, which is real and was not on anyone's list**: a
second session starting cold costs the live session's next first call **~3.5 s**.
It is rare, it is not addressed by anything built tonight, and it belongs to the
eviction family rather than to the fold or the seal.

## What must not be quoted from Part R

* **489 ms as "the new TTFT."** n=14, one evening, one speaker, and `2–10 min` is
  an empty class.
* **The uncached column as representative** — 4 of 14 rows, biased toward calls
  that complete.
* **Any verdict on (2).** These turns do not span a fold.
* **3,963 ms as an outlier.** It is accounted for, and the account names a failure
  mode nothing tonight fixes.

# Part S — the regression: four hours with no embeddings

## What broke, and when

Instrument B added `system_sha` as a **required** field on `LedgerRow` and updated
**one of its two** construction sites. `grep -n 'LedgerRow(' brain/src/brain/gateway/*.py`
returns two lines: `gateway.py:204` (the call path, updated) and
**`gateway.py:443` (the embed path, not updated)**. Every embed raised
`TypeError: LedgerRow.__init__() missing 1 required positional argument: 'system_sha'`.

**Window: 2026-09-18T23:29:37Z → 2026-09-19T03:34:08Z, 4 h 05 m.**
`grep -ac 'embed failed' ~/.local/state/hexapod/log/brain.log` → **44**, including
`recall: gateway.embed failed`. So **both** turn embedding and recall's own
embedding failed, and every turn in that window may carry no embedding.

The log line was `embed failed for turns row NNNN (run rXXXX); the turn is
unaffected` — **and the turn was indeed unaffected, which is exactly why it stayed
quiet.**

## The three failures of method, with their evidence

**1. A publish preceded by the changed module's tests instead of the whole tree's.**
Every agent tonight was told *"run only your own tests — no `make test`, no
whole-tree pytest"*, to keep a heavy run off a live box. **Five successive builds
reported green while sixteen tests were failing.** The narrowing protected the
regression, not the box.

**2. A required field added to a shared type without checking its construction
sites.** The check is one command and returns two lines.

**3. A warning in the output used to confirm a restart healthy, not chased.** The
`embed failed` lines were in the same read used to call the 23:29Z restart clean,
and were noted at 00:39Z as *"two warnings I want to understand"* — then not
pursued. **A log line says what it protected, not what it lost.**

## The fix

`system_sha=None` at the embed site, **spelled out rather than defaulted**, with
the reason in a comment: a default is what would let the next required field land
on one site and leave the other incomplete — the same failure with a new field.

## The tree's true state, recorded rather than tidied

Full `pytest tests` after the fix, run twice (the second with `-p no:randomly`, so
the result is reproducible and not an ordering artefact): **2 failures, neither
from tonight's four changes, and neither fixed here.**

* **`tests/deploy/test_perception_unit.py::test_the_env_example_holds_no_secret`
  is a FALSE POSITIVE.** `deploy/perception.env.example:276` reads *"bills 3,615
  prompt tokens on both, in 3.54 s on Tier A and 2.26 s on Tier B"* — prose. The
  test uppercases the file before matching `TOKEN`, so lowercase "tokens" trips
  it. **No secret is exposed**; the file was read rather than the test's name
  trusted. Added by `6ab54e8` at **08:28:32Z on 2026-09-18** — **red for nineteen
  hours**, the same methodological failure with a longer fuse, and predating this
  session's work.
  **Deliberately not made to pass.** The fix is to reword the prose. **Relaxing a
  secret scanner's assertion so the tree goes green is the wrong move**, and doing
  it inside a restart window would be worse.
* **`tests/rules/test_body_volume.py::test_the_converge_order_names_volume_last`** —
  the converge order names `mute` where the test expects `mood`, and is short one
  item. Genuine code/test drift, not tonight's, and it gets its own look rather
  than a guess taken at 03:33Z.

## What must not be quoted from Part S

* **"The turn is unaffected" as meaning nothing was lost.** Recall lost four hours.
* **The secret-scan failure as a leaked secret.** It is prose, verified in the file.
* **"Two failures" as the tree's baseline.** Both are defects, merely older ones.

## Part S.1 — what the embed outage actually cost, and why no backfill ran

Read under the repair rule: store opened `mode=ro`, nothing written, no service
touched, no embed call made.

**34 turns lost a vector they should have had.** Population: `turns` rows with
`ts` in the outage window and no row in `embeddings` for them.

```sql
SELECT count(*) FROM turns t
WHERE t.ts>=? AND t.ts<=?
  AND NOT EXISTS (SELECT 1 FROM embeddings e
                  WHERE e.source_table='turns' AND e.source_id=t.id);
```

(run under `.venv/bin/python` with `sqlite_vec` loaded; plain `sqlite3` answers
`no such module: vec0`.)

* Turns in the window: **36**, ids **6513–6548, contiguous**, 18 user / 18
  assistant, sessions `reachy` and `reachy-iv`.
* With an embedding: **0**. Without: **36**.
* Real turn activity spans **00:39:41Z → 02:23:49Z**, not the full 4 h 05 m — the
  rest of the window was silence.

**The 36-versus-44 reconciliation**: the 44 log lines are **34** `embed failed for
turns row` plus **10** `recall: gateway.embed failed`. The two turns in the gap
(ids 6537, 6539) have **blank text** and were skipped by `_embed_row`'s guard
(`turn/engine.py:3469`) — never attempted, and correctly so. **34 lost a vector;
2 were never eligible.**

**The acceptance condition is settled: no partial rows are possible.** Three
independent confirmations — the code path (`context/recall.py:445` awaits
`gateway.embed` and only then calls `write_embeddings_for`; the `TypeError` was
raised **inside** the gateway call, strictly before any write); the schema
(`store/store.py:521` raises `ColumnError` without vector/`source_table`/
`source_id`, and vec0 rejects NULL metadata, so a placeholder is not
constructible); and the data (`source_ids with >1 embeddings row: 0`, `embeddings
rows with null/blank text: 0`). **A missing embedding here is total absence, never
a partial row, so the double-embed risk for this window is nil.**

**No backfill path exists.** All 250 `jobs` rows, both `[project.scripts]` blocks
and `tools/` were searched; `write_embeddings_for`/`embed_turn` are called only
from the live turn path, the tests, and one bench script. **And the comments at
`engine.py:3462` and `recall.py:452` both promise that "a re-embed job can find
rows with no `embeddings` row" — that job was never written.** The design
anticipated exactly this failure and left the recovery unbuilt.

### The finding that stopped the repair

**Scoping a backfill to "turns with no embedding row" selects 373 rows, not 36**:
170 blank-text (correctly skipped, and must stay skipped) and **169 non-blank rows
outside the window, spanning 2026-09-06T07:14:33Z → 2026-09-15T20:58:11Z.**

Those 169 predate tonight's defect by days and their cause is **unknown**
(INFERRED: earlier skips, pre-recall-era turns, or a second undiagnosed defect). A
backfill written tonight against the natural predicate **would have silently swept
them in** — the first tool ever to write vectors outside the turn path, encoding
an unexamined predicate.

### Why nothing was written tonight

Not because the repair is wrong: the window is clean and precisely bounded (ids
6513–6548 with `length(trim(text))>0`, n=34, an explicit id range rather than the
general predicate). Because **no routine exists**, so repairing means writing new
code against the live store at night; because **the 169 are undiagnosed**; and
because the brain is live and writing to that store right now.

**And the loss is bounded**: 34 turns over ~104 minutes are absent from *vector*
recall. The turns themselves are intact in `turns` and `turns_fts`, so **FTS
recall over that stretch still works.** Degraded recall, not corruption.

**Recommendation carried forward: diagnose the 169 first, build the re-embed job
the comments already promise, and run it against the id range in daylight.**

## Part S.2 — the two older failures closed

Both were red while the tree looked green, and neither was tonight's regression.

### The secret scan, made precise rather than relaxed

The old assertion uppercased the whole file and substring-matched, so prose tripped
it. The new one matches **an assignment**: a name *ending* in `TOKEN`/`KEY`/
`SECRET`/`PASSWORD`, then `=` or `:`, then a **non-empty** value
(`tests/deploy/test_perception_unit.py:134-215`).

**A commented-out key still matches, deliberately** — `#API_KEY=live` is a leaked
key, not a comment. An empty declaration (`PERCEPTION_SEV_KEY=`) is a template and
does not.

**The planted case was seen to fail the real test**: `X_TOKEN=abc123` appended to
`deploy/perception.env.example` gave `AssertionError: assert ['X_TOKEN=abc123'] ==
[]`; the file was then restored, and `git diff -- deploy/perception.env.example`
is empty. **A scanner made precise without that demonstration is only a scanner
made quieter.** Verified independently here: prose → `[]`, `X_TOKEN=abc123` →
caught, `#API_KEY=live` → caught, `PERCEPTION_SEV_KEY=` → `[]`.

**The prose at `:276` is unchanged** and is asserted verbatim in the new test, read
off disk so it cannot drift. Rewording it to dodge the scanner was the wrong fix
and was not done.

**And the old `.replace("BRAIN_TOKEN", "")` was worse than it looked.**
`BRAIN_TOKEN` has never appeared in `perception.env.example`
(`git log -S'BRAIN_TOKEN'` over all history is empty; the `.replace` is in the
file's birth commit `460a5edc`) — **INFERRED**: carried in from the brain's
template. Deleting that one spelling **blinded the scan to a real
`BRAIN_TOKEN=<secret>`** and did nothing for `CONSOLE_TOKEN=`
(`brain.env.example:931`) or `BRAIN_VOICE_TOKEN=` (`:490`). The new rule covers all
three on their merits, and `BRAIN_PREFIX_WARM_MAX_TOKENS=8` is a count, not a
credential.

### The converge order: the fixture was the drift, not the order

**Neither side's order was wrong.** The contract
(`docs/contracts/body-protocol-v2.md:270-278`) names `mood` (conditional), `mute`,
`beeps`, `rest` (conditional), `volume` — exactly `body/v2.py:142`'s
`CONVERGE_ORDER`.

The failure was the **test's fixture**. Task 43 Part B.4 moved the mood row to
`row_keys.MOOD_STATE_KEY = "mind.mood"` with `updated_at` / `suggested_emotion` /
per-episode `intensity` (`body/server.py:230-258`), and `test_body_volume.py` still
wrote the **pre-B.4 shape**, which `_mood_frame` cannot read — so contract step 1
never fired and `mood` never entered the order. **A test asserting against a shape
the code stopped writing**, silently, since task 43. Fixture updated to what the
mind actually writes; **no production code changed.**

Suites: `tests/deploy/` and `tests/rules/` — before, exactly those two failures;
after, **3961 passed, 11 skipped**. The two files alone: **18 passed**.

# Part T — a fold happened, and (2) has its first verdict

**Ryan, on these turns, verbatim:** *"I didn't notice any issues with the
conversation, no slow turns and no cut sentances"*.

21 first calls, 05:03:48–05:13:58Z, off the per-call rows with `tags.burst="1"`,
`consumer=turn`, `session=reachy`. **Median TTFT 523 ms** (n=21) against tonight's
**1,463 ms** baseline. All but one fall in the `<2 min` class (n=20, median
**523 ms**); no `2–10 min` or `>10 min` member in this window.

## The fold, and what the turn after it cost

**A fold fired at 05:11:31Z** — `blocks 16 → summary`, prefix **27,200 → 16,000**
— the first fold under `max_blocks 16`. The reseal rows show the run-up: blocks
grew **0 → 16** from 04:58:59Z, i.e. **about sixteen terminal turns between
folds** where the old budget of 8 would have folded at eight.

**The first call after that fold, 05:11:37Z, read 523 ms.**

The comparison that matters, like-for-like on "the first call after a fold":

| | prefix after | first call after | TTFT |
|---|---|---|---|
| **before (2)**, 22:42:24Z | 13,600 | uncached 1,886 | **2,118 ms** |
| **after (2)**, 05:11:37Z | 16,000 | — | **523 ms** |

**That is (2)'s first verdict row**: the fold still resets the prefix, but the
turn that follows it no longer pays 2 s. **n=1 fold**, so it is a row and not a
finding — but it is the row (2) was waiting for, and it falls on the right side.

Uncached where the rows carry it: **445 and 381** (2 of 21 — the completed
minority, per Part R's rule).

## The periodic warm reaches 17, and a correction to my correction

The sealed-tail warm at **05:16:16Z**: `prompt 21,617 / cached 21,600`,
**`uncached 17`**, `clean=True`, `sealed_tail=True`.

**So "uncached reads 17 when the prefix is resident" is true after all**, and my
retraction of it was wrong. I saw **653** two minutes after a restart, reasoned
that the unsealed transcript always sits above the seal, and concluded 17 was
unreachable in practice. **It is reached whenever history is fully sealed**, which
is the resting state between turns — the 653 was a process two minutes old with
~640 tokens not yet sealed. **A number read once at an unrepresentative moment,
generalised into a rule.**

The rest of the series shows the other state plainly: `uncached 817` on warm after
warm — **800 + 17**, one block short, which is Part Q's **reseal-cold** class
appearing exactly where it should as history grows a block. And one row at
`uncached 2,814, clean=FALSE` — the shared-counter-window guard firing again on
concurrent warms.

**Embeds over the same window: 59 rows, 0 errors.**

## What must not be quoted from Part T

* **523 ms as "the new number."** n=21, one conversation, one silence class.
* **(2) as verdicted.** One fold. The claim is "the first post-fold call did not
  pay 2 s", not "the budget change is proven".
* **17 as the warm's usual cost.** It is the resting value with history sealed;
  `817` is the value while history is growing, and both are normal.

## Part R.2 — the 4,903 ms first call, and Part R's failure mode recurring

**16:22:02.380Z, session `reachy`, `burst=1`, `ttft 4,903 ms`, `prompt 17,992`,
`cached` null (aborted).** Read the way Part R read the 3,963 ms row.

```
16:21:47.625  warm                       ttft   711 ms   p 17,617 / c 16,800
16:21:52.346  mind.intent                ttft 1,938 ms
16:21:55.408  appraiser                  ttft 5,006 ms   p  5,096 / c  4,800
16:21:55.717  turn  reachy-iv            AmbientAborted
16:21:56.061  reseal reachy-iv  FIRST    blocks 0 -> 1   prefix 14,400 -> 15,200
16:22:01.463  mind.intent                ttft 1,051 ms
16:22:01.820  warm                       ttft 4,919 ms   p 15,217 / c 14,400
16:22:02.380  turn  reachy  burst 1      ttft 4,903 ms   p 17,992
16:22:03.981  appraiser                  ttft 3,578 ms
16:22:05.182  turn  reachy  burst 2      ttft   560 ms   p 18,011 / c 17,600
```

**`reachy-iv` woke and built its prefix from zero** — a `first` reseal at
16:21:56, prefix 14,400 → 15,200 — and **the warm for that new prefix took
4,919 ms** (`p 15,217 / c 14,400`: 817 uncached, the reseal-cold block plus the
tail). **Ryan's turn arrived 560 ms later and took 4,903 ms — within 16 ms of the
warm it was sharing the engine with**, which is the signature of two calls
progressing together rather than one waiting for the other.

**This is Part R's failure mode, second occurrence**: *a second session starting
cold costs the live session's next first call.* Part R measured ~3.5 s on
2026-09-19T02:06:22; this is **~4.9 s**, sixteen hours later, with the same
shape — a `reachy-iv` first reseal, an aborted `reachy-iv` turn, an `appraiser`
alongside, and Ryan's first call landing in the middle of it.

**And it is the case the +70 ms contention measurement explicitly did not
cover.** That measurement's own "must not be quoted" list reads: *"**'Speech never
queues behind a describe' as proven.** It holds by batching, at
`--max-num-seqs 8`. **A batch that is full would not behave this way, and that
case was not measured.**"* **This is that case** — not a describe, but the same
mechanism: at 16:22:02 the batch held a 15,217-token cold warm, an appraiser, a
`mind.intent` and Ryan's turn.

**The SEV stage is not implicated.** No `perception.sev` row overlaps the window
at all; the motion side had woken, but no clip was in flight at this submit.

**The continuation exonerates the prefix**: burst 2, 2.8 s later, read **560 ms**
at `cached 17,600` — the same session, the same prompt, once the cold work
cleared.

## What must not be quoted from Part R.2

* **"A second session costs 4.9 s."** n=2 across sixteen hours (3.5 s and 4.9 s),
  and both had an `appraiser` alongside.
* **The 16 ms agreement as proof of batching.** It is consistent with it and is
  one pair.
* **SEV as exonerated generally.** It is exonerated *here*, by the absence of any
  overlapping clip row — and a filtered describe writes no row, so absence of a
  row is not absence of a call. The engine metrics were not sampled at this
  moment; that is the instrument this account lacks.
