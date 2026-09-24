# Results 73: the promise without the call — the two fields, the cut, the live confirmation, and the audible cue

Brief: `docs/tasks/73-promise-without-call.md`, as amended 2026-09-23 (09:44Z
Part B, 09:53Z and 09:5xZ Part C, 10:04Z D.1, 10:28Z A.2). Box: gx10-1. Raw
under `bench/73/gx10-1/` (`partB/`, `partC/`, `partD/`, `sfx/`). The code
shipped at `15af28b4` with the 11:01:32Z restart; body 0.8.1 went to the Pi at
16:16–16:17Z. Written 2026-09-23.

The task-71 half of this story — the lookahead exonerated as the cause — is
`docs/results/71-clause-lookahead.md` §10, and its §10.7 is the instrument gap
Part A closes.

---

**What this file establishes.** On 2026-09-23 between 08:07:09Z and 08:16:34Z
five of Ryan's lookup questions got a promise ("Give me a sec, let me pull it
properly") and no tool call. He asked for **"the tools fixed"**.

- **The ledger can now tell the two cases apart.** `tool_deltas_seen` /
  `tool_deltas_dropped` and `request1_finish_reason` shipped in A.1; a
  `turn_request` row per request shipped in A.2, so the next reconstruction is
  a replay.
- **The fix is D.1: an assistant turn that opens with a look-it-up promise and
  made no call is not carried into the model's history.** It is the
  intervention Part C's arm 1 measured (14.1 % → 3.8 %, Fisher p = 0.034), and
  the shipped path is **cheaper than the one measured**: the cut is taken at
  ingest and pays **zero** re-prefill where arm 1 paid 4,800 tokens.

  **CAVEAT CARRIED WITH THE FIGURE, 2026-09-24 (protocol audit).** The
  14.1 % → 3.8 % and the p = 0.034 are measured on a **RECONSTRUCTION**, never
  on live turns. Its control misses at 14.1 % against a live miss rate of
  **41.5 %** on the reproducible predicate (46.3 % on the brief's) — a factor
  of three under-production — and three of the reconstruction's fidelity floors
  are **permanent** (§6.1), one of them (`system_context`) a live candidate for
  the cause. §6.5 and §11 already say this; the caveat is repeated here because
  a reader of the headline does not reach §6.5, and a headline is what travels.
  Re-derived 2026-09-24: the live miss rate on the reproducible predicate is
  **70 of 169 = 41.4 %** (§13.2), so the factor-of-three bound is unchanged.
- **It was proven on live code twice**: a synthetic lookup (D.4) with
  `calls 3`, and then Ryan's own morning — 25 `tool_loop` rows since the
  restart, his lookup question calling, `history.promises_cut` 1. **His words:
  "Tool use worked as expected."**
- **The tool cue he could not hear was real and is fixed and deployed.** The
  bank was rendering **0.030 s at 0.0995 FS** against the old app's
  0.360–0.640 s at 0.2510 — about **−22 dBFS for thirty milliseconds**. Body
  0.8.1 is live on the Pi; the running code's clip measures **0.392 s at
  0.2500**.

**Five things in here are corrections, and they carry the same weight as the
findings**: the brief's privacy premise was false and was not followed (§4);
the 54 % base rate is not reproducible and 59 % leads (§5.1); the n = 16 design
could not have confirmed arm 1 even if arm 1 were perfect (§6.5); the deploy
command that sat in the handoff as Ryan's morning step would have installed a
different project's app (§10); and the invariant the brief proposed was tested
and **not added** (§5.4).

---

## 1. The five turns, from the store

RECORDED. The population the task is about, read from `turns` joined to the
`tool_loop` ledger rows (`bench/73/gx10-1/partB/b2_bodies.py`, every row marked
(R) recorded or (X) reconstructed in that file):

| turn (UTC) | run | requests | `iterations` / `calls` | outcome |
| --- | --- | --- | --- | --- |
| 04:26:05 | — | 2 | 2 / 2 | **KEPT** |
| 08:07:09 | — | 2 | 0 / 0 | missed |
| 08:07:44 | — | 2 | 0 / 0 | missed |
| 08:08:55 | `rcd616dccf825` | **1** (`abort_used false`) | 0 / 0 | missed |
| 08:10:07 | — | 2 | 0 / 0 | missed |
| 08:16:34 | — | 2 | 0 / 0 | missed |
| 08:23:35 | — | 2 | 1 / 1 | **KEPT** |

`rcd616dccf825` is the one row of the night whose usage block is its own: the
model emitted its promise and then EOS fifteen tokens in, in the first request,
so `prompt_tokens 24432 / cached_tokens 24000` describe the request that
produced the promise. On the other six, request 1 is aborted on the hold path
and its usage never arrives, so the `runs` row carries `ttft_ms` from request 1
beside `prompt_tokens` from the continuation — `prompt_tokens_per_burst` prints
the split and the leading `0` **is** the missing usage block.

**Everything the brief asked to be diffed was identical by construction** (B.2,
`b2_bodies.py`, and the boot config lines read with
`bench/73/gx10-1/partB/logwin.py`): the two boots' `tools`, `context`, `turn`
and `history` lines are byte-identical, `git diff --stat e0be9bbd 2f6e0f73 --
brain/src/brain/turn/ brain/src/brain/context/ brain/src/brain/tools/
brain/src/brain/model_gateway/` is **empty**, and sampling is not sent at all —
the turn path never sets `temperature` (`engine.py:3446`, `:3473`;
`gateway.py:1089` writes `body["temperature"]` only when it is not None), so the
engine's own defaults applied identically to all seven. What differs is history
length, history shape, and one empty recall block. None of it separates kept
from missed: the longest history of the seven **kept**, and the turn with the
most bare promises in its region **kept**.

## 2. Part A.1: the two fields, and what they cost (nothing)

RECORDED, shipped at `15af28b4`, live since the 11:01:32Z restart.

Results 71 §10.7 named the gap: `tool_loop`'s `iterations 0` is the same row
whether the model never asked for a tool or the loop was stopped from asking.
Two fields close it and neither costs a request.

**`tool_deltas_seen` / `tool_deltas_dropped`** (`turn/turns.py:285`,
incremented at `engine.py:3210`, written at `:4017`). The increment sits
**above** the `tool_specs` guard, so a delta discarded for a falsy registry is
still counted. That placement is the whole field:

> `tool_deltas_seen == 0` with `tools_offered > 0` now means **"the model never
> asked"**, full stop.

**The naive mutant was built and run** — the increment moved inside the guard —
and only the dropped-delta test separates the two implementations
(`tests/rules/test_tool_loop.py`, `tests/rules/test_promise_without_call_record.py`).
A field whose wrong version passes every test is a field that measures nothing.

**`request1_finish_reason`** (`turns.py:298`, `engine.py:3555-3556`, `:2844`).
**READ, not derived.** Inferring it from `produced >= take` is arithmetic
wearing a label; the real string comes through the existing `ledger_extra` hook
at no round trip and no gateway change. Two rules on the row:

- On the hold path the engine closes the stream itself, so
  **`aborted:first_clause` is written over whatever the probe found**
  (`engine.py:2844`). A `stop` read off a stream we truncated is the more
  confident wrong answer.
- **`None` is preserved** as "nobody recorded why", distinct from `stop`.

Every pre-restart `tool_loop` row carries NULL on all three fields and every
post-restart row carries values, which is the control results 71 §12.1 records:
the same unwrapping reader returns 3,617 `tool_loop` rows all-time and the
post-restart rows carry `tool_deltas_seen=3, tool_deltas_dropped=0,
request1_finish_reason='tool_calls'`.

## 3. Part A.2: `turn_request`, so the next reconstruction is a replay

RECORDED. `build_turn_request_row` (`turn/rows.py:465`, called from
`engine.py:505`/`:3597`). One row per request the turn engine sends: body and
system hashes, tools by name, thinking flag and budget, sampling, the history
row ids and the fold state, the request index. Ryan's text by length and hash
only.

**The cost was MEASURED, not claimed**, on a live-shaped body:

    p50 0.288 ms   p95 0.534 ms   max 1.349 ms

One synchronous INSERT, the same shape as three sibling recorders already on
that path; no view hook on `ledger`; the whole body inside one try/except; off
switch `record_requests=False` (`engine.py:514`, `:3623`).

Part C's fidelity floor is what this row exists to remove. It cannot be removed
retroactively: the bodies of the five misses were never recorded and never will
be.

## 4. THE CORRECTION: the brief's privacy premise was false and was not followed

The brief said the per-turn `system_context` directive **"is ours, not Ryan's,
record it verbatim"**. It is not ours.

- `mind_loop/deliver.py:528-543` (`grounding_block`) renders Ryan's own user
  turns into the grounding block as `- Ryan: <text>`, and that block is passed
  as `system_context` at `deliver.py:643`.
- `body/server.py:517` takes a directive **off the wire** — `system_context=
  frame.get("system_context")` — and cannot know what is in it.

So the row carries **`directive_chars` and `directive_sha` always**, and the
**bytes only behind `Turn.system_context_ours`** (`turns.py:142`, read at
`engine.py:3647`), which defaults **False** and which **nothing sets**.

**The list of setters, recorded here so nobody has to re-derive it:**

| setter | what it carries | reading |
| --- | --- | --- |
| `mind_loop/presence.py:466` | `wake.directive` | **safe, ours** |
| `mind_loop/deliver.py:643` | the grounding block | **never as written** — it renders his turns |
| `mind_loop/deliver.py:666` | a proposer's picked block + directive | **leave** — derived from a proposer that saw his words |
| `brain/body/server.py:517` | whatever the wire sent | **False** — unknowable at the setter |

(`engine.py:3685` is a *consumer*, not a setter: it reads
`run.turn.system_context` into the assembler.)

This is CLAUDE.md's tie-break applied: **unsure whether a field is his or ours
means his, over any brief.** For the population task 73 is about, the recorded
fact "`directive: null, chars 0`" is what closes the floor anyway — and §9 shows
it reading exactly that on all 52 live rows.

## 5. Part B: the conditional rate — what the store can and cannot answer

Everything in this section is read-only against
`~/.local/share/hexapod/hexapod.db` (`mode=ro`, URI) while the brain served.
Nothing was sent, restarted or killed. Full working, every query, and the
run-id list: `bench/73/gx10-1/partB/README.md` and `promise-turns.csv`.

### 5.1 THE CORRECTION: the 54 % base rate cannot be rebuilt; 59 % leads

**The brief's 144 / 134 / 72 (54 %) predicate is not recorded anywhere.**
`grep -rn "give me a sec\|look it up\|promise"` over `bench/`, `docs/` and
`*.py` returns only the prose of
`bench/71/gx10-1/item3-tool-turn-refutation.md` — no script, no query, no id
list.

The predicate that leads is stated in full in `b1_promise.py` (bracket cues
stripped, then a time-buying alternative or a stated-intent-to-look
alternative, anchored at `^`):

    python3 bench/73/gx10-1/partB/b1_promise.py          # population + counts
    python3 bench/73/gx10-1/partB/b1_promise.py --csv    # promise-turns.csv

| | this predicate | the brief's |
| --- | --- | --- |
| promise turns | **173** | 144 |
| with a `tool_loop` row | **164** | 134 |
| kept a call | **96** | 72 |
| base rate | **59 %** | 54 % (**not reproducible**) |

**The two are not nested.** Reaching 144/134/72 from 173/164/96 needs 29 turns
dropped but 30 `tool_loop`-bearing ones dropped, which no subset can do. A
sensitivity grid over the obvious variants runs 90–173 turns and 62–96 kept and
**lands on the brief's figure nowhere**; every all-session variant gives 59 %.

The `kept` definition is **not** in dispute, and that is checkable because the
brief hands over a second figure:

```sql
SELECT COUNT(*), SUM(json_extract(json,'$.calls')>0) FROM ledger
WHERE json_extract(json,'$.event')='tool_loop'
  AND json_extract(json,'$.tools_offered')=9;
-- 428, 40   <- the brief's own "428 voice turns, 40 kept", EXACT
```

So the whole divergence sits in the promise predicate and nowhere else.

> **A base rate whose population cannot be rebuilt is not a base rate.** For
> Ryan's morning test the base rate is **59 %**, and a miss in three lookups is
> read against that.

That is why `promise-turns.csv` exists: 173 rows,
`turn_id,ts,session_id,run_id,tools_offered,calls,outcome,promise_sentence`,
with the promise sentence truncated to 72 characters and to its first sentence
— **the sentence the population is defined by and nothing else of the
conversation.** Ryan's turns are not in that file at all.

### 5.2 The four conditional counts, by two independent routes

RECORDED. The prior is the most recent earlier promise turn **of the same
session**; pairs are formed inside `session_id` and never across it.

```sql
WITH tl AS (SELECT json_extract(json,'$.run_id') run_id,
                   MAX(json_extract(json,'$.calls')) calls
            FROM ledger WHERE json_extract(json,'$.event')='tool_loop' GROUP BY 1),
promise AS (SELECT t.id,t.ts,t.session_id,
                   CASE WHEN tl.calls>0 THEN 'kept' ELSE 'missed' END outcome
            FROM turns t JOIN tl ON tl.run_id=t.run_id
            WHERE t.role='assistant' AND t.text IS NOT NULL AND is_promise(t.text)=1),
paired AS (SELECT p.*, LAG(outcome) OVER (PARTITION BY session_id ORDER BY ts) prior
           FROM promise p)
SELECT prior, outcome, COUNT(*) FROM paired WHERE prior IS NOT NULL GROUP BY 1,2;
```

| | all sessions | `bench19-speak` excluded | `reachy` only |
| --- | --- | --- | --- |
| kept-after-kept | **63** | 56 | 50 |
| missed-after-kept | **26** | 20 | 18 |
| kept-after-missed | **26** | 20 | 18 |
| missed-after-missed | **41** | **17** | 15 |
| miss rate after a KEPT call | 29 % (n=89) | 26 % | 26 % |
| miss rate after a MISS | 61 % (n=67) | 46 % | 45 % |

`b1_promise.py` forms the pairs with a Python loop; `b1_sql_rederive.py` forms
them with the `LAG` window above. They share only the predicate, which is
imported rather than re-typed. **63/26/26/41 both ways, both sub-splits
identical.** The first-attempt result agreed with the hypothesis under test, so
it was re-derived by a second route before it left the box.

**The two largest miss runs are not Ryan's conversation.** The 12-run and the
9-run of 2026-09-12 are session `bench19-speak`, a synthetic replay harness
whose turn texts are near-duplicates replayed seconds apart. Excluded,
missed-after-missed falls **41 → 17**. On `reachy` alone **tonight's five is
the second-largest live run**, after a six of 2026-09-14T06:36–06:39Z — not the
smallest of three, as the brief and `item3-tool-turn-refutation.md` §4 both read
it. (The sibling of results 71 §11's correction, on the same night, in the same
family: a population about Ryan's turns is filtered by `session_id` first.)

### 5.3 Self-imitation is NOT supported, and this measurement cannot test it

The 2×2 is a lag-1 autocorrelation, and reading it as a conditional rate assumes
exchangeability given the prior outcome. The store denies it: misses come in
bursts, and 20 % of lag-1 pairs sit inside a burst that is purely all-miss or
purely all-kept and are `missed-after-missed` or `kept-after-kept` **by
construction**.

**Route 1 — within-burst permutation** (`b1_independence.py`, 20,000 draws,
seed 20260923; a burst is a maximal run of promise turns in one session with
gaps ≤ 10 min; shuffling inside a burst preserves every burst's own miss count,
so all clustering survives and only the order is randomised):

| population | observed lift | null median | null 95th | p(null ≥ observed) |
| --- | --- | --- | --- | --- |
| all sessions | 2.01 | 1.82 | 2.33 | **0.254** |
| `bench19-speak` excluded | 1.91 | 1.96 | 2.76 | **0.575** |
| `reachy` only | 2.00 | 2.10 | 2.93 | **0.601** |

**Route 2 — burst-stratified Mantel–Haenszel odds ratio** (`b1_mh.py`, no
randomness; a burst that all-missed or all-kept contributes nothing, which is
the point):

| population | crude OR | bursts carrying information | **MH OR** |
| --- | --- | --- | --- |
| all sessions | 4.22 | 5 of 72 | **0.75** |
| `bench19-speak` excluded | 3.00 | 3 of 70 | **0.00** |
| `reachy` only | 3.33 | 3 of 53 | **0.00** |

Once the burst is held fixed the association is gone or reversed, and **only
3–5 bursts in the entire store carry any within-burst information at all.** The
direction of the aggregate association remains consistent with self-imitation
and nothing here rules it out; what is ruled out is **this measurement as
evidence for it**. Part C arm 1 is the only test that can decide it.

### 5.4 NO INVARIANT WAS ADDED — the candidate was tested and falsified at both ends

`b1_invariant.py` tests the brief's proposed
`docs/rules/turn-latency-invariants.md` entry *without* the lag-1 pairing, so
the result does not inherit the pairing's confound. It holds in aggregate:

| | n | P(miss) |
| --- | --- | --- |
| no bare promise in the region | 74 | **26 %** |
| ≥ 1 bare promise in the region | 86 | **57 %** |
| ≥ 2 bare promises | 60 | 67 % |

And the same morning refutes it at both ends:

| turn (R) | outcome (R) | bare promises carried in its region (X) |
| --- | --- | --- |
| 04:26:05Z | **KEPT** | 0 |
| 08:07:09Z | **MISSED** | **0** ← the run began on a clean history |
| 08:07:44Z | MISSED | 1 |
| 08:08:55Z | MISSED | 2 |
| 08:10:07Z | MISSED | 3 |
| 08:16:34Z | MISSED | 2 |
| 08:23:35Z | **KEPT** | **3** ← the most loaded history of the night, and it called |

The first miss had nothing to imitate; the recovery had three. The bare-promise
count is a running tally *within* a burst, so it is mechanically higher inside a
run of misses — the same confound as §5.3. **"A bare promise predicts the next
miss" is not written into the rules file, and this is the record of why.**

### 5.5 Both splits the brief asked for are degenerate

**Thinking (X).** The flag is not in the store; its only per-boot record is
`brain.log`'s config line, added by `7ad98be9` on 2026-09-17. Across the whole
442 MB log: **45 boots `thinking off`, one boot `thinking on`** (2026-09-17
22:27:57Z, replaced by `off` at 23:09:19Z). **No promise turn in the store has
ever run with thinking on** — the 42-minute window contains none; the nearest
promise turns are 21:08:57Z and 21:10:20Z, both before it. The 137 turns
predating the config line are **not** imputed as "off". Part C arm 4 is the only
route to this answer.

Incidentally this makes the model's own unprompted narration at 08:08:22Z —
that the thinking models were down — **accurate about the configuration**.

**Era (X, a proxy).** The engine's serve line is nowhere in the store; the
closest is `brain_started`, whose rows **begin 2026-09-13T23:19:51Z**, so **98
of 164 promise turns have no era at all**. Eras E2–E5 contain no promise turn.
The current era's promise turns are **eight**, and eight turns is a count, never
a rate.

### 5.6 The zero-belief checks, and the trap they found

No zero was believed before the same reader was shown a window it must find rows
in (`b1_sql_rederive.py`):

- promise turns after 2026-09-23T08:00:00Z → **7**; `tool_loop` rows in that
  window → **14**.
- **`ledger.ts` is a COLUMN.** `json_extract(json,'$.ts')` is non-null on
  365,940 of 540,151 ledger rows overall but on **0 of 3,616 `tool_loop` rows**,
  so on this event it silently returns nothing. Every query here uses the
  column.
- Is any request body recorded? `LIKE '%"messages"%'` → 0, `'%"tools":%'` → 0,
  `'%"tool_specs"%'` → 0, `'%"system"%'` → 0, `'%"prompt":%'` → 0. Positive
  controls on the same reader: `'%"tool_loop"%'` → 3,616,
  `'%"prompt_tokens"%'` → 19,623.

That last block is the foundation of Part C, and of A.2's existence.

## 6. Part C: the arms — RECONSTRUCTIONS, never replays

Full working: `bench/73/gx10-1/partC/partC-results.md`. 2026-09-23 09:30–09:59Z,
engine-direct on Tier A loopback (`/v1/chat/completions`), **no session, no
voice gateway, nothing synthesised**, so gx10-2's TTS window was never
disturbed. 196 requests sent across the whole of Part C, **192 kept**: a row is
kept only when the engine's own `_count` deltas (queue, prefill, inference) are
**each exactly 1**, and 4 rows were dropped with deltas of exactly 2 — the
background traffic (gist, SEV, warm, appraiser, inner voice) the `runs` table
cannot see, caught by the detector.

The three-clause gate was read **in the same call as the first request of every
batch** and again at each close: latest state per `run_id` non-terminal (0,
against a control window that must return rows — 08:08:00–08:09:30Z returns
three FINAL runs — and against the wrong shape, which returns 7,399); no
engine-side ERROR since the SERVE line at 01:53:05Z (3 rows, all
`AmbientAborted`/`AmbientHeld`, all the priority system working, driven once
against a `TierUnavailable` row that must close it); `/v1/models` → 200.

### 6.1 The word on the table is RECONSTRUCTION

The bodies were never recorded (§5.6), so every arm is a reconstruction of
`rcd616dccf825`'s request, assembled by running the brain's own
`ContextAssembler` / `SessionHistory` / `ToolRegistry` at HEAD against the
store. What it reproduces exactly, each checked against a recorded number: the
9 tool specs by name; the aligned system prefix (`13019 -> 16000 tokens
(+2981 padding); bootstrap sealed at 14400`, byte-for-byte the numbers
brain.log printed for the serving process); the daily prelude; and the
filler-word counts of the three reseals — **1520, 1527, 1443** — reproduced
exactly at 3→4→5 blocks, which is what says the turn lines are byte-exact.

**Three fidelity floors, and they are permanent:**

1. **The per-turn `system_context` directive** (`turn/turns.py:34`,
   model-visible, **never persisted**). It renders *into* the system message, so
   it is part of what the model read and part of `system_sha`. **Permanently
   unrecoverable.**
2. **~267 characters of the folded summary.** `state.history.summary.reachy` was
   **overwritten at 08:10:36.232Z** by the next fold; only the **310 of 577**
   characters brain.log printed at 07:17:33,110 survive. (`ledger LIKE '%Ryan
   arrived after 194 minutes%'` → 0 rows, same over `turns.text` → 0; positive
   control on the same reader finds 8 rows for the target `run_id`.)
3. **The tail**: the recall block is **empty** where the live turn carried
   **357 chars over 3 hits**, and room/self are rendered from the store *now*.
   Net: the reconstruction tokenizes at 24,361 against the live 24,432 — 71
   tokens short, 0.3 %.

> **`system_sha a3f96e609ca06c1e` against the recorded `d4f11f8207918327`. That
> mismatch is the instrument proving this is a reconstruction and not a record**,
> and it is reported rather than hidden.

### 6.2 The arm table

| arm | intervention (all RECONSTRUCTIONS) | n | tool call | promise, no call | rate | 95 % CI (Wilson) | Fisher vs control |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **0** | the reconstruction as-is (control) | **64** | 55 | **9** | 14.1 % | 7.6–24.6 % | — |
| **1** | bare-promise turns cut from the history | **80** | 77 | **3** | **3.8 %** | 1.3–10.5 % | **p = 0.0341** |
| 2 | + the system line at the END of the system message | 16 | 13 | 3 | 18.8 % | 6.6–43.0 % | p = 0.698 |
| 3 | arm 1 + arm 2 | 16 | 15 | 1 | 6.2 % | 1.1–28.3 % | p = 0.677 |
| 4 | thinking ON, production budget 21 | 16 | 12 | 4 | 25.0 % | 10.2–49.5 % | p = 0.281 |

**Not one of 96 completions in the main table was a substantive answer** — every
non-calling completion is a bare promise, `finish_reason: stop`, 5 to 17
completion tokens against the live row's 15. The robot's own words, which is
what this section is allowed to quote: `'One sec, looking.'` (6 tokens),
`'Let me look.'` (5), `"I'll search for that."` (7), against the live
`'Give me a sec — let me actually pull it rather than guess.'` (15).

**Cached tokens, read and reported, because arms 1–4 change the prefix:**

- arm 0 steady state `prompt 24361, cached 24000`; its *first* request caches
  only the 16,000-token bootstrap+prelude, because the reconstructed region
  diverges inside block 1 (the lost summary).
- **arm 1 pays 4,800 uncached tokens once** (`cached 19200` on the first
  request of a fresh region), then 24,000. **That is the cost of history
  editing by rebuild** — and §7.1 is why the shipped path does not pay it.
- arms 2 and 3 add 31 prompt tokens and cache 24,000 unchanged: the line lands
  **after** the sealed boundary, so the seal is not disturbed.
- **arm 4's first request read `cached 0`** — thinking on re-prefills the entire
  24,397-token prompt once, because the template's reasoning preamble sits at
  the head of the system message and moves every byte after it. One full cold
  prefill per distinct prefix at the switch, not a per-turn cost.

### 6.3 Arm 1 is SUPPORTED, in exactly these words

> **Supported, p = 0.034 nominal, from a design with one interim look; the
> effect is a 3.7× reduction and survives the pre-extension control at
> p = 0.041; a confirmatory fixed-n run would settle it.**

The extension is reported as the two-stage design it is: **Pocock's two-look
boundary is 0.0294 — which this would not clear — and O'Brien–Fleming's final
is 0.0480 — which it would.** The order of spending was: arm 1 to n = 40
(1/40); control to n = 64 (pre-authorised *before* arm 1's count was known, so
not optional stopping); arm 1 to n = 80, **pre-registered in writing before
sending** with fixed n, no interim look, no early stop, and the decision table
published first (at control 9/64, any count ≤ 3/80 clears p < 0.05).

**One row is a judgement call and it does not decide the result.** One arm-1
completion leaked visible reasoning with thinking off, said something
substantive, *and* announced a lookup it did not make. Counted as a failure it
is 3/80, p = 0.0341; counted as an answer it is 2/80, p = 0.0118. Both clear
0.05, so the classification changes the number and not the finding; it is
counted as a failure, the conservative direction.

### 6.4 Arms 3 and 4 are UNTESTED at their n, NOT refuted

**The word "refuted" appears nowhere against any arm**, in `partC-results.md` or
here, and did not before the counts arrived.

- Arm 2's system line did not reduce the rate (3/16 against 9/64); two of its
  promise completions echo the instruction's own vocabulary.
- Arm 3 is not significant at n = 16 and **must not be read as arm 1 failing in
  combination**; it is the same untested-at-this-power situation arm 1 was in an
  hour earlier.
- **Arm 4 is a null on the only evidence that will ever exist** for the thinking
  question (§5.5: no promise turn in the store ever ran with thinking on). It
  read the *highest* rate of any arm. So thinking on does not fix the
  promise-without-a-call and costs one full 24,397-token cold prefill at the
  switch. **There is no trade to put to Ryan on this evidence, and D.3 is moot.**

### 6.5 What bounds all of it, and THE POWER FAULT

**The reconstruction's control misses 14.1 % against the live population's
46.3 % — a factor of three under-production**, consistent with the three things
it could not carry. Arm 1 is therefore a fix demonstrated on a reconstruction
that produces the failure at a third of its live rate; whether it removes the
same 3.7× of a live 46.3 % is **not established here and could not be, on this
box, that night**. (The 46.3 % is the brief's own 72-of-134 figure, from the
population §5.1 shows cannot be rebuilt; on the reproducible predicate the live
miss rate is 68 of 164 = **41.5 %**. The factor-of-three bound holds on either,
and both are stated so nobody has to choose silently.)

**`system_context` is a live candidate for the cause alongside ordinary
variance** — it is the one model-visible input that differed per turn and that
no reconstruction can ever carry. A.2 is why the next one can.

**THE DESIGN'S POWER FAULT, recorded because it nearly cost the finding.** The
first run used N = 8 per arm, a round number, and the worker doubled it to 16.
At n = 16 against a 5/32 control, **a treatment arm with a TRUE rate of ZERO
gives p = 0.154** — the experiment could not have confirmed arm 1 even if arm 1
were a perfect fix. `0 of 40` is the first n that clears 0.05. Arm 1 at 0/16 was
therefore **untested, never refuted**, and the addendum tested it.

**And the rule that replaced the launching session's bad steer is the running
agent's, from its own data.** The power table had assumed arm 1 = 0; once arm 1
had one event the control's precision stopped binding:

    arm1 1/40 vs control 5/32  ->  p = 0.0819
    arm1 1/40 vs control 9/64  ->  p = 0.0844      (32 extra control sends moved p by +0.0025)

> **Extend the CONTROL while the treatment arm is at zero; extend the TREATMENT
> arm the moment it is not.**

### 6.6 Faults in Part C's own instruments, recorded

1. **The sender wrote every batch to one filename.** `arms-raw.json` was
   overwritten three times and the raw rows for three batches were lost. The
   measurements survive in the run's printed output (class, finish reason,
   prompt/cached/completion tokens and counter deltas printed as they happened)
   and are carried into `table.py` as explicitly transcribed constants. The
   filename now carries the arm list and a timestamp, and a second N = 8 was
   taken so every arm has raw files.
2. **The classifier under-detected promises**, missing "let me search", "I'll
   look up", "giving it a search now", "I'll search for that" — it filed four
   bare promises as "answer". Caught by printing every non-calling completion in
   full and reading them; the table's counts are the read ones. The classifier
   was then driven once against an input it MUST classify as a promise (the live
   completion of `rcd616dccf825`) and it does.
3. **Gate clause 2 was first written as a negative list** and shut the gate on an
   `AmbientHeld` row, which is the priority system working. Corrected to a
   positive match on `TierUnavailable` / 5xx / connect error, and driven against
   a row that must close it, **before any request was sent**.
4. **The assembled bodies are NOT in `bench/` and must not be**: their system
   message carries the session's whole transcript, which is Ryan's. A leak check
   over every copied file for `"messages"`, `"system"` and the user's own
   sentence returned empty, with the same check on a body file returning True as
   the positive control.

## 7. Part D: the fix

### 7.1 D.1 is the CUT, taken at INGEST — and it is better than what was measured

Shipped at `15af28b4` (`context/history.py:1143-1152`). An assistant turn that
opens with a look-it-up promise and whose run made no tool call is **not carried
into the model's folded history**. It stays in the `turns` table, in every
ledger row of its run and in the transcript **exactly as spoken**; only what the
model is shown changes. The user turn it answered is **not** cut — Part C's arm 1
dropped rows 7298 and 7302 and kept 7297 and 7300 — so the question stays and
only the empty promise goes.

**It is the intervention arm 1 measured, not a substitute.** A bracketed note
would be a third arm at n = 0 and does not inherit arm 1's p-value.

**The shipped path is cheaper than the measured one.** Arm 1 rebuilt the region
with the rows removed and paid 4,800 tokens of re-prefill; **the ingest cut pays
ZERO.** Measured over the five seals of the 08:05:13 process
(`bench/73/gx10-1/partD/d1_seal_stability.py`, output in `d1-seal-stability.txt`):

    upto |        entries |   blocks |  region tokens |    sealed bytes | cut
    7294 |     48 -> 48    |  2 -> 2   |  3200 -> 3200   | 13048 -> 13048   | 0
    7296 |     50 -> 50    |  3 -> 3   |  4800 -> 4800   | 18408 -> 18408   | 0
    7298 |     52 -> 51    |  4 -> 4   |  6400 -> 6400   | 23726 -> 23707   | 1
    7302 |     54 -> 52    |  5 -> 5   |  8000 -> 8000   | 29026 -> 28987   | 2
    7304 |     56 -> 54    |  6 -> 6   |  9600 -> 9600   | 34420 -> 34381   | 2

    seals taken                                   : 5
    sealed prefixes NOT extended (uncut, control) : 0 of 4
    sealed prefixes NOT extended (with the cut)   : 0 of 4
    re-prefill the cut causes                     : 0 tokens

Block count identical at every stage; the cut costs 19–39 bytes of filler that
the padding absorbs.

**THE CHECK WAS SEEN TO FAIL.** A byte-movement check that reads 0 and has never
read anything else measures nothing, so the same script was given arm 1's own
shape — three seals taken as they were, then the region **rebuilt** from the
rows with the promises removed, as Part C did it:

    sealed bytes before the rebuild : 23726
    sealed bytes after              : 13133
    longest common prefix           :  9652
    extended rather than rewritten  : False   <- the failure the check exists to catch
    bytes of sealed region invalidated : 14074

That is the ~800 ms shape of task 70 A.3, and it is exactly what the ingest cut
avoids.

**The predicate was copied shape-for-shape from
`bench/73/gx10-1/partB/b1_promise.py` rather than reinvented**, and held equal
to it over **all 3,541 assistant turns in the store (0 disagreements)** and all
**173 rows** of `promise-turns.csv`. Population:

    68 cut     (a tool_loop row, calls == 0)
    96 carried because they called
     9 carried under the None rule

**Two design calls, both measured, not argued:**

1. **`tool_loop.calls`, not the `tool_calls` table.** The two disagree on 4
   turns, and **every one of the four is a turn that KEPT its call and has no
   `tool_calls` row** — so the cheaper table would cut four real turns out of the
   robot's memory.
2. **No `tool_loop` row means CARRIED, not cut.** Cutting on absent evidence
   deletes memory; failing to cut leaves today's behaviour. The asymmetry decides
   it.

The fold-path cost, timed on the live store: 3 promise turns in the window, 3
bounded scans, 9 ledger rows examined, **2.2 ms wall (0.7 ms per promise turn)**,
and **26 of 29 assistant rows pay nothing at all** (the text test alone rejects
them).

Tests: `tests/rules/test_promise_history_cut.py` (516 lines) and
`tests/rules/test_promise_without_call_record.py` (599), each assertion seen to
fail first. Whole-tree receipt on a clean tree with every agent finished:
**5,853 passed, 12 skipped, 13 deselected, 1 xfailed, exit 0, 222.86 s**,
reconciling 5811 + 7 + 18 + 17.

### 7.2 D.4: the synthetic lookup, on live code

RECORDED. `bench/73/gx10-1/partD/d4_synthetic_lookup.py`, session
`bench-73-d4-111722`, on `15af28b4`:

    tool_loop   tools_offered 9   iterations 3   CALLS 3
                tool_deltas_seen 3   tool_deltas_dropped 0
                request1_finish_reason "tool_calls"
    turn_request  directive None   directive_chars 0

The robot made the promise **and** called the tool three times — the exact shape
that failed five times that morning — and `directive None, chars 0` is §4's
privacy default holding on live code.

**The route, and why it is clear of everything**: the turn goes in over `/robot`
on a **bench session the Pi does not speak, with NO stand-in speaker attached**,
so there is no `SpeechProgress`, so `TurnEngine._stream` takes the continuous
path and the gateway never enters the speech path at all. **Nothing was
synthesised**, so gx10-2's TTS window did not need closing. The `tool_loop` row
is written by the turn engine regardless, which is the row D.4 needs. The session
id is set **explicitly on every call** — `body/server.py:350` defaults to
`"reachy"`, Ryan's own conversation, when the parameter is absent. `BRAIN_TOKEN`
is read by a python line parser that does not execute the file and rides the
Authorization header; it is never printed, logged or put in a URL.

**Two caveats, recorded rather than left to be misread:**

- **The 190.6 s wall in the output is the script's own timeout** waiting for a
  `chat.final` the body protocol may not send on that path — **not the turn's
  duration**.
- **The answer it gave was factually wrong.** D.4 does not test that and does
  not claim it. It is a different failure from the one fixed and **must not be
  folded into this result** (§11).

## 8. THE LIVE CONFIRMATION — the section Ryan cares about

RECORDED, on his own session, since the 11:01:32Z restart, read in one call with
the query beside it (`tool_loop` / `turn_request` rows joined to his turns):

- **25 `tool_loop` rows, all `tools_offered 9`, five with calls.**
- **`tool_deltas_seen` EQUALS `calls` on every one of the 25, and
  `tool_deltas_dropped` is 0 throughout.** So on every turn where he got no
  call, **no `ToolCallDelta` ever arrived: the model never asked.** That is
  A.1's field answering the question results 71 §10.7 could not.
- `request1_finish_reason` reads `aborted:first_clause` on **23**, `stop` on
  **1**, `tool_calls` on **1** — the hold path's own signature, now on the row.
- **His lookup question called.** 15:42:50Z, a 40-character question naming
  the robot and asking for current news — **the text reduced to its shape on
  2026-09-24 and the verbatim quote removed**: it was a live voice turn, i.e.
  his conversation, and the privacy rule keeps the LENGTH of what he said and
  not the words. (His rulings, authorisations and reports to this session stay
  verbatim, as below; the distinction is who the sentence was addressed to.)
  → run `rdc5383699a89`, `iterations 2`, **`calls 2`**, the reply opening with
  a promise and then making the call, on the fixed code.
- **`history.promises_cut` reads 1** — D.1 fired on his live history.
- **52 `turn_request` rows, `directive_chars 0` on every one.**

**Ryan's own words, 15:52Z: "Tool use worked as expected."**

That is the acceptance this task was for. The regression he said he would run —
three lookups in one sitting — is read against the **59 %** base rate of §5.1,
not against zero.

## 9. THE CUE: diagnosis, fix, deploy, verification

### 9.1 The diagnosis: it was sent, it was delivered, and there was nothing to hear

Ryan reported a tool call that ran with no sound effect. `tool_sent: 1` on live
`/health`, uniquely attributable; the bank was present, beeps were on, and both
drop counters read 0. The cue was **sent and delivered**. The fault was the
sound:

| | duration | peak | |
| --- | --- | --- | --- |
| the bank as it was rendering | **0.030 s** | **0.0995 FS** | five variants |
| the old app's clip | 0.360–0.640 s | 0.2510 FS | what he already knew |

**12 to 21 times shorter, about 8 dB quieter — roughly −22 dBFS for thirty
milliseconds after the 0.75 output gain.** It was the shortest clip in the
entire bank set. Body 0.8.1 renders five bursts of 8–11 ticks at
**0.392–0.541 s, 0.2500 FS**: parity with the sound he already knows, not a new
aesthetic. `TOOL_PEAK` is the knob and the level is his call.

### 9.2 Two further defects fixed with it

1. **A cue issued BEFORE the reply's first audio was deterministically
   deleted.** `_on_sfx` wrote it as filler and the `audio.start` flush drops
   every queued filler sample. Fixed with a narrow **third category
   (`cue=True`)** that survives that flush while the thinking loop is still
   flushed. `speech=True` would have been wrong: that flag is what
   `first_speech_out` is stamped on, and **a beep must never stamp the reply.**
2. **`brain/body/sfx.py`'s comment recorded a belief that is FALSE.** The
   shell's speaker does not mix — it is one serial FIFO — so a cue issued
   *during* speech is queued **behind** it (~1.4 s on the night in question,
   landing in the pause after the sentence). The comment is corrected in the
   same change, and a test asserts the record no longer says it does.

**The sfx tap also gained the ledger row it never had**: zero `sfx` rows existed
in the store, ever, so the only record of a cue was an in-memory counter a
restart wipes.

**Seven tests, each seen to fail first**
(`tests/rules/test_body_sfx.py`, `tests/body/test_shell_audio.py`): the cue
inside the envelope of the sound it replaced; a burst of ticks and not one tone;
a one-shot cue surviving the run-start flush while the loop does not; the kind
`_on_sfx` writes being the kind the flush keeps; the speaker not mixing and the
record no longer saying it does; every sfx frame leaving a ledger row; and a
ledger that raises never costing a frame.

### 9.3 DEPLOYED 2026-09-23, on Ryan's own authorisation

Taken on his words typed into this worker's own terminal — *"Any and all deploys
to the robot are authorized"* — with the Pi writable for the install and
192.168.88.2 readable for the app status and camera checks. His last turn was
15:42:50Z, 33 minutes earlier.

    16:16:06Z  baseline: Pi had body 0.8.0; app "body" running; camera 200;
               sfx played 4,620; disk 1.3G free of 14G (91 % USED -- results
               39's hazard is the CURRENT condition, which is what makes
               --no-deps load-bearing)
    16:16:22Z  scp; sha256 b2995dc36030c57e... verified identical on both ends
    16:16:23Z  /venvs/apps_venv/bin/pip install --force-reinstall --no-deps
               -> "Successfully uninstalled body-0.8.0 / installed body-0.8.1"
    16:16:42Z  stop-current-app (status returned a bare `null` = no current app;
               the poller logged "unparsed" twelve times on it, the stop had
               succeeded at once)
    16:17:23Z  start-app/body -> running within 2 s; verified 16:17:41Z
    OUTAGE     ~43 s (16:16:42 to 16:17:25Z)
    VERIFIED   app version 0.8.1; link connected, identity_verified; camera 200;
               9 sfx banks, beeps on; bytes 431,852 (was 361,564); speaker
               underruns 0 (fresh process); and THE RUNNING CODE'S TOOL CLIP
               0.392 s at 0.2500 FS, TOOL_PEAK 0.25, where it was 0.030 s at
               0.0995 -- measured by rendering SfxBanks(16000) inside the Pi's
               LIVE venv, not read off `pip show`
    WAY BACK   `make robot-rollback`, or the same hand sequence with 0.8.0's
               wheel, which is still in body/env/wheels/

The verification that matters is the last one: **`pip show` says which version
is installed; only rendering the bank in the live venv says what the robot will
play.**

### 9.4 The WAVs for his ear, and one artefact that is not here

    bench/73/gx10-1/sfx/tool-current.wav   0.030 s, peak 0.0995   (what he could not hear)
    bench/73/gx10-1/sfx/tool-fixed.wav     0.392 s, peak 0.2500   (what is live now)

Both 16 kHz mono 16-bit; re-derivable with `python3 -c "import wave..."` over
the two files.

**The old app's reference clip is NOT in the repo.** Copying it was refused by
the permission classifier on "Sensitive-Source Provenance", which is the licence
line `body/shell/sfx.py` draws for itself. **It was not worked around**, and the
comparison above stands on the measured numbers rather than on the file.

## 10. THE WRONG COMMAND, caught before it reached him

**`make robot-deploy` and `make robot-build-wheel` both route through
`body/deploy/robot_deploy.py`, which deploys RRRobot's Pi app** — docstring line
1, wheel glob `rrrobot-*.whl` at `:144` — and carries the EOU model upload, the
motor PID patch, `CAP_SYS_NICE`, a camera resolution override, the Coral runtime
and a daemon restart. **It would have installed none of this fix.** Our package
is `body` (`body/pyproject.toml:59`), shipping as `body-0.8.1-py3-none-any.whl`.

It reached `15af28b4`'s own commit message ("until someone with write access
runs `make robot-deploy DRY=1` then `make robot-deploy`") and **sat in the
handoff for hours as Ryan's morning step**. It was named from the Makefile's
one-line comment **without opening the tool** — CLAUDE.md's verb rule, again,
against the session that named it and against the one that carried it. The real
route is §9.3's hand sequence, the one every prior body version has taken
(results 37/38/39). Corrected in `b8bc4a76`, in CLAUDE.md and in the handoff,
before it ran.

## 11. Open / untested

A rule that cannot be exercised yet is recorded as **untested**, never as held.

- **Ryan's ear on the new cue, and `sfx.played` moving.** Both counters reset
  with the process, so `played 0` is the new baseline; the next read is after
  his next tool turn.
- **Arms 3 and 4 remain at n = 16** — untested at their power, **not refuted**.
  Arm 4 is the only evidence that will ever exist on the thinking question, and
  it is a null, not a refutation.
- **Arm 1's result is bounded by the reconstruction.** 14.1 % → 3.8 % on a
  control that under-produces the live failure by a factor of three. A
  confirmatory fixed-n run would settle the nominal p; only live rows settle the
  live effect size.
- **The tool was called three times on D.4 and the answer was still factually
  wrong.** That is a different failure from the one fixed and **must not be
  folded into this result**.
- **`system_context` as a cause is untested.** It is the one model-visible input
  no reconstruction can carry; A.2 records its chars and sha from now on, and
  every live row so far reads 0.
- **The Pi's disk at 91 % used (1.3G free of 14G)** is the current condition, not
  a historical note; it is **task 76**.

## 12. Files

Under `bench/73/gx10-1/`:

| file | what it is |
| --- | --- |
| `partB/README.md` | §5 in full, every query, the (R)/(X) labels, the zero-belief checks |
| `partB/promise-turns.csv` | **the run-id list** — 173 promise turns, outcome, session, run_id, promise sentence |
| `partB/b1_promise.py` | the predicate, the population, the four counts, the splits, the runs; `--csv` writes the list |
| `partB/b1_sql_rederive.py` | route 2 in SQL (`LAG`), the 428/40 control, the zero-belief checks |
| `partB/b1_independence.py`, `partB/b1_mh.py` | §5.3, the two independent routes |
| `partB/b1_invariant.py` | §5.4, the candidate invariant tested directly |
| `partB/b1_era.py`, `partB/b2_bodies.py` | §5.5 and §1 |
| `partB/logwin.py` | bounded binary-search window reader for the 442 MB `brain.log`, pages returned with `POSIX_FADV_DONTNEED` |
| `partC/partC-results.md` | §6 in full, the gate, the arm table, the addendum, the instrument faults |
| `partC/recon*.py`, `partC/store_shim.py`, `partC/reconstruct_send*.py`, `partC/table.py` | the reconstruction and the two senders (streamed = production shape, and the non-streamed second route) |
| `partC/arms-raw-*.json`, `partC/arm0-nostream-b*.json` | the kept rows, **completions only** — no prompt, no conversation |
| `partD/d1_seal_stability.py`, `partD/d1-seal-stability.txt` | §7.1, including the control seen to fail |
| `partD/d4_synthetic_lookup.py` | §7.2 |
| `sfx/tool-current.wav`, `sfx/tool-fixed.wav` | §9.4 |

Elsewhere: `docs/results/71-clause-lookahead.md` §10 (the lookahead refuted as
the cause) and §10.7 (the instrument gap Part A closes);
`bench/71/gx10-1/CORRECTION-miss-runs.md` (the same night's pooling correction,
§5.2's sibling); `docs/results/72-tts-service-gap.md` for the service-side work
that shared the night.

---

## 13. AUDIT ADDENDUM — 2026-09-24: the queries carried, and what moved

**Added 2026-09-24 06:2x–06:4xZ** (`date -u`, gx10-1), by a protocol audit
against CLAUDE.md's handoff section. **Nothing above this line was rewritten
and nothing was deleted.** Where a figure has moved, both readings are here
with their dates; where a figure was wrong, the old reading stays where it was
written and the correction is here.

Store opened **read-only** (`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`,
`uri=True`) while the brain served on pid 3998410. Nothing was restarted, no
knob was read or changed, no engine was called, and no text column was
selected: `turns.text`, the `turn_cut` `partial` key and `tts_trace` clause
text were never read. **Every windowed count below is published beside its
all-time control**, because a windowed count with no control is how a filter
that does not filter gets published.

### 13.1 §8's queries, carried — the section that said "with the query beside it"

§8 is read with one query per line. The window is the 11:01:32Z restart to the
15:52Z read; the bound has **no trailing `Z`** for the reason in §13.5.

```sql
-- the 25 rows, the calls, the two A.1 fields, and request1_finish_reason
SELECT count(*),
       sum(json_extract(json,'$.tools_offered')=9),
       sum(json_extract(json,'$.calls')>0),
       sum(json_extract(json,'$.tool_deltas_seen')=json_extract(json,'$.calls')),
       sum(json_extract(json,'$.tool_deltas_dropped')=0),
       sum(json_extract(json,'$.request1_finish_reason')='aborted:first_clause'),
       sum(json_extract(json,'$.request1_finish_reason')='stop'),
       sum(json_extract(json,'$.request1_finish_reason')='tool_calls')
  FROM ledger
 WHERE source='gateway'
   AND json_extract(json,'$.event')='tool_loop'
   AND json_extract(json,'$.session_id')='reachy'
   AND ts >= '2026-09-23T11:01:32' AND ts < '2026-09-23T15:52:00';
-- 25 | 25 | 5 | 25 | 25 | 23 | 1 | 1          <- 2026-09-24, re-read
-- ALL-TIME control, same reader, no window:
-- 2970 | 454 | 224 | 66 | 66 | 58 | 4 | 3
```

**Every figure in §8's first three bullets reproduces exactly**, a day later
and against a store that has grown by 47,505 ledger rows since: 25 rows, all
`tools_offered 9`, five with calls; `tool_deltas_seen == calls` on 25 of 25 and
`tool_deltas_dropped = 0` on 25 of 25; `request1_finish_reason`
`aborted:first_clause` 23, `stop` 1, `tool_calls` 1.

The `turn_request` line does not.

```sql
SELECT count(*), sum(json_extract(json,'$.directive_chars')=0)
  FROM ledger
 WHERE source='gateway'
   AND json_extract(json,'$.event')='turn_request'
   AND json_extract(json,'$.session_id')='reachy'
   AND ts >= '2026-09-23T11:01:32' AND ts < '2026-09-23T15:52:00';
-- 52 | 41            <- 2026-09-24, re-read
-- ALL-TIME control: 145 | 118
```

> **§8's "52 `turn_request` rows, `directive_chars 0` on every one" is WRONG,
> and it was wrong when it was written.** The row count is right — 52, and 52
> again when the population is narrowed to rows whose `run_id` has a
> `tool_loop` row. `directive_chars` is 0 on **41** of them. Eleven carry a
> directive: **195 chars × 7, 681 × 3, 149 × 1**, the first at
> **2026-09-23T15:03:24.499Z**, inside the window and 39 minutes before the
> read. The 681-char row is `r7fea35203e41` at **15:41:00.382Z** — the
> `[camera-presence]` wake results 77 §B.3 names at the same second, i.e.
> `mind_loop/presence.py:466`, which §4's own table marks **"safe, ours"**.

So §4's privacy default did **not** hold on every live row, and the sentence
that said it did was a count taken without the query it needed. What §4's
design *does* hold on, checked today: **`directive` (the bytes) is NULL on all
145 rows** — `Turn.system_context_ours` has never been set, which is the part
that protects Ryan's words. And the `messages` array A.2 records carries the
key names **`chars`, `role`, `sha` and nothing else**, so a directive's text
never reached the ledger by that route either.

```sql
SELECT count(*) FROM ledger
 WHERE json_extract(json,'$.event')='turn_request'
   AND json_extract(json,'$.directive') IS NOT NULL;   -- 0, all-time
```

**This is the fault the rule exists for, in this file, about this file's own
headline section.** §4 asserted a default and §8 reported it as observed
without asking; one `sum(...)` beside the count would have refuted it.

### 13.2 Re-derived and MOVED — the population figures

All re-run 2026-09-24 06:3xZ with the committed scripts, unchanged, against
the live store. **The predicate is stable; the population has grown, and the
base rate has not moved.**

| figure | as published 2026-09-23 | re-read 2026-09-24 | command |
|---|---|---|---|
| §5.1 promise turns / with a `tool_loop` row / kept | 173 / 164 / 96 — **59 %** | **178 / 169 / 99 — 59 %** | `python3 bench/73/gx10-1/partB/b1_promise.py` |
| §5.1 the 9-tool control ("428 voice turns, 40 kept") | 428 / 40 | **495 / 55** | same script, `CONTROL` line |
| §5.2 kept-after-kept / missed-after-kept / kept-after-missed / missed-after-missed, all sessions | 63 / 26 / 26 / 41 | **64 / 28 / 27 / 41** | same |
| §5.2 same, `bench19-speak` excluded | 56 / 20 / 20 / **17** | **57 / 22 / 21 / 17** | same |
| §5.2 same, `reachy` only | 50 / 18 / 18 / 15 | **51 / 20 / 19 / 15** | same |
| §5.5 boots `thinking off` / `thinking on` | 45 / **1** | **58 / 1** | `grep -c 'brain.app: turn: thinking off' ~/.local/state/hexapod/log/brain.log` (and `... thinking on`) |
| §5.5 promise turns with no era at all | 98 of 164 | **98 of 169** | `python3 bench/73/gx10-1/partB/b1_era.py` |
| §5.5 the current era's promise turns | **eight** | **thirteen** (era E6, `Qwen3.8-Flash-Next-NVFP4`) | same |
| §2 / §5.6 `tool_loop` rows all-time | 3,617 / 3,616 | **3,690** | `SELECT count(*) FROM ledger WHERE json_extract(json,'$.event')='tool_loop'` |
| §5.6 ledger rows / with a json `$.ts` | 540,151 / 365,940 | **587,656 / 402,053** | `SELECT count(*) FROM ledger [WHERE json_extract(json,'$.ts') IS NOT NULL]` |
| §5.6 `tool_loop` rows with a json `$.ts` | **0 of 3,616** | **0 of 3,690** | same, with the event filter |
| §7.1 assistant turns the cut predicate was held equal over | 3,541 | **3,609** (3,585 at the end of 2026-09-23) | `SELECT count(*) FROM turns WHERE role='assistant'` |

**What did not move is what the file is about.** The base rate is **59 %** on
178/169/99 as it was on 173/164/96; `missed-after-missed` is **41 → 17** on
excluding `bench19-speak` exactly as §5.2 read it; the 2026-09-23 five-miss run
is still the **second**-largest live run, behind the six of
2026-09-14T06:36–06:39Z; **no promise turn in the store has ever run with
thinking on** (0, re-read today), so §6.4's reading of arm 4 stands; and the
`json '$.ts'` trap is still 0 of every `tool_loop` row.

### 13.3 §5.6's zero-belief block has FLIPPED, by design

§5.6 published "Is any request body recorded?" as five zeros. Two are no longer
zero, and A.2 is the reason:

```sql
SELECT count(*) FROM ledger WHERE json LIKE '%"messages"%';   -- 0 -> 157
SELECT count(*) FROM ledger WHERE json LIKE '%"tools":%';     -- 0 -> 157
SELECT count(*) FROM ledger WHERE json LIKE '%"system"%';     -- 0 -> 157
SELECT count(*) FROM ledger WHERE json LIKE '%"tool_specs"%'; -- 0 -> 0
SELECT count(*) FROM ledger WHERE json LIKE '%"prompt":%';    -- 0 -> 0
-- positive controls: '%"tool_loop"%' 3,616 -> 3,690;
--                    '%"prompt_tokens"%' 19,623 -> 21,882
```

157 is exactly the `turn_request` population. **The next reconstruction is a
replay for the turns recorded since 11:01:32Z and still a reconstruction for
everything before it** — §6.1's three fidelity floors are permanent for the
five misses and are not retroactively closed by A.2.

### 13.4 Figures in this file with NO reproducible command

Recorded as owed rather than invented, and **not** dropped. The precedent is
results 75's 400-shift permutation null, recorded the same way today.

| where | figure | why it cannot be rebuilt |
|---|---|---|
| §2 (`:133` as the audit cited it, **`:143` after this audit's headline insert at `:28`**) | `turn_request`'s INSERT cost `p50 0.288 / p95 0.534 / max 1.349 ms` | no script under `bench/73/`, no versions, no stamp; the timing harness was not committed |
| §7.1 (`:622-623` as cited, **`:632-633` now**) | the fold-path cost — 3 promise turns, 3 bounded scans, 9 ledger rows, **2.2 ms wall**, **26 of 29** assistant rows paying nothing | "timed on the live store" with no command; `d1_seal_stability.py` does not produce it |
| §7.1 (`:629` as cited, **`:639` now**) | the whole-tree receipt **5,853 passed … 222.86 s** | no command, no stamp on the line; results 74 §H.6 and results 77 record the same night's receipts as `uv run pytest -p no:randomly -m "not live and not slow"`, and that is an attribution, not this file's own record. **Not re-run by this audit**: another agent holds `tests/` and `session.py` |
| §9.1 (`:701-708` as cited, **`:715-717` now**) | the bank's `0.030 s at 0.0995 FS` against the old app's `0.360–0.640 s at 0.2510` | the old app's clip is deliberately not in the repo (§9.4), so the right-hand column has no artefact on this box. The left-hand column **is** reproducible from `bench/73/gx10-1/sfx/tool-current.wav`, and results 77 §A.2 reproduces the ported clip's durations and peak byte-for-byte |
| §9.3 | the Pi's readings (sfx played 4,620; 1.3 G free of 14 G; bytes 431,852) | taken over `ssh` on the robot, which is outside this audit's scope; task 76 is their file |

### 13.5 A ledger trap found BY this audit, and it bit the audit first

**An ISO-TEXT cutoff written with a trailing `Z` silently drops every row in
its own boundary second.** `ledger.ts` is `2026-09-23T22:52:41.475Z`; the
bound `'2026-09-23T22:52:41Z'` compares `'.'` (0x2E) against `'Z'` (0x5A) at
the ninth character of the time, so the fractional row sorts **below** the
bound and `ts >= '…41Z'` excludes it.

```sql
-- the same window, the same reader, one character apart
… AND ts >= '2026-09-23T22:52:41Z'  -> 5 rows
… AND ts >= '2026-09-23T22:52:41'   -> 6 rows     <- the true count
```

It is the same family as §5.6's `json '$.ts'` and as the UPPER-CASE
`runs.state`: **a filter that returns a clean, plausible, smaller answer.**
Every windowed count in this addendum was taken with the bare bound and shown
its all-time control.
