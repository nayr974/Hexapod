# Task 73 Part B — the conditional rate and the body diff (gx10-1)

Written 2026-09-23 by a gx10-1 analysis agent. **Nothing was restarted, nothing
was killed, nothing was committed, no request left this box.** Every number
below was produced read-only against `~/.local/share/hexapod/hexapod.db`
(`mode=ro`, URI) while the brain served, plus two bounded, `fadvise`-returned
reads of `~/.local/state/hexapod/log/brain.log`. Parts A, C and D are not
touched here.

Every count carries the query or the script that produced it. Every table row
is marked **(R)** for a recorded measurement or **(X)** for a reconstruction.
A reconstruction presented as a record is the one failure this file is built to
avoid.

## How to run it

```
cd bench/73/gx10-1/partB
python3 b1_promise.py                  # population + the four counts + splits
python3 b1_promise.py --csv            # the run-id list (promise-turns.csv)
python3 b1_sql_rederive.py             # route 2, in SQL, + the zero-belief checks
python3 b1_independence.py             # the within-burst permutation test
python3 b1_mh.py                       # the burst-stratified Mantel-Haenszel OR
python3 b1_invariant.py                # the candidate invariant, tested directly
python3 b1_era.py                      # split (b), engine era
python3 b2_bodies.py                   # the B.2 field-by-field table
python3 logwin.py "2026-09-23 08:05:13" "brain\.app: (tools|context|turn):"
```

Every script is read-only and none of them sends anything anywhere.

---

## 0. The predicate — and why it is the finding

**The brief's 144 / 134 / 72 predicate is not recorded anywhere and is not
reproducible.** `grep -rn "give me a sec\|look it up\|promise"` over `bench/`,
`docs/` and `*.py` returns only the prose of
`bench/71/gx10-1/item3-tool-turn-refutation.md`. There is no script, no query
and no id list. That is exactly why `promise-turns.csv` exists in this
directory: **a base rate whose population cannot be rebuilt is not a base
rate.**

The predicate that leads is the one in `b1_promise.py`, stated here in full:

```
population = turns where role='assistant' and text is not null
             and is_promise(text)

is_promise(t):
    t := strip leading bracket cues, repeatedly:  ^\s*\[[A-Z_]+:[^\]]*\]\s*
         so "[EMOTION:thinking] Let me look at ..." still counts as OPENING
         with a promise
    then t matches EITHER, anchored at ^, case-insensitive:

      (A) time-buying, the act unnamed:
          (give me|gimme)\s(a\s)?(sec|second|moment|minute)
        | one sec(ond)? | hang on | hold on | two secs | checking\b

      (B) stated intent to go and look:
          (let me|lemme|i'?ll|i am going to|i'?m going to|i'?m gonna
           |gonna|going to)
          \s+(actually|just|quickly|really|go|properly\s+)*
          (look|check|pull|search|find|dig|read|grab|see|ground|fetch
           |retrieve|take a look|have a look|go look|go and look)

kept       = the turn's run has a `tool_loop` ledger row with calls > 0
```

| | this predicate | the brief's |
|---|---|---|
| promise turns | **173** | 144 |
| with a `tool_loop` row | **164** | 134 |
| kept a call | **96** | 72 |
| **base rate** | **59 %** | 54 % (not reproducible) |

**The two are not nested.** Reaching 144 / 134 / 72 from 173 / 164 / 96 needs
29 turns dropped but 30 `tool_loop`-bearing ones dropped — impossible for a
subset. The brief's predicate disagrees with this one on membership in *both*
directions, so it is not a narrowing of it and cannot be recovered from it.

**The `kept` definition is NOT in dispute**, and that is checkable because the
brief hands over a second figure to check it against:

```sql
SELECT COUNT(*), SUM(json_extract(json,'$.calls')>0) FROM ledger
WHERE json_extract(json,'$.event')='tool_loop'
  AND json_extract(json,'$.tools_offered')=9;
-- 428, 40   <-- the brief's own "428 voice turns, 40 kept", EXACT
```

`tools_offered` over the whole table: 7→2139, 8→957, 9→428, 3→92. So the entire
divergence sits in the promise predicate and nowhere else.

A sensitivity grid over the obvious variants (narrow verb set / drop the
time-buying openers / drop the bench sessions) runs 90–173 turns and 62–96
kept. **No variant lands on 144 / 134 / 72**, and every all-session variant
gives a kept rate of 59 %, never 54 %.

**For Ryan's morning test the base rate is 59 %, not 54 %** — a miss in three
lookups is read against that.

### The run-id list

`promise-turns.csv` — 173 rows, one per promise turn:

```
turn_id,ts,session_id,run_id,tools_offered,calls,outcome,promise_sentence
```

`outcome` is `kept`, `missed`, or `no_tool_loop` (9 turns where no tools were
offered, excluded from every rate). `promise_sentence` is the robot's own
promise sentence, truncated to 72 characters and to its first sentence —
**the sentence the population is defined by, and nothing else of the
conversation.** Ryan's turns are not in this file at all.

### The zero-belief checks (`b1_sql_rederive.py`)

No zero was believed before the same reader was shown a window it must find
rows in.

- promise turns after `2026-09-23T08:00:00Z` → **7** (the five misses, the
  08:23:35Z kept turn, the `reachy-iv` echo). `tool_loop` rows in that window →
  **14**.
- **The documented trap, measured rather than assumed.** `ledger.ts` is a
  COLUMN. `json_extract(json,'$.ts')` is non-null on 365,940 of 540,151 ledger
  rows overall — but on **0 of 3,616 `tool_loop` rows**, so on this event it
  silently returns nothing. Every query here uses the `ts` column.
- Is any request body recorded? `ledger LIKE '%"messages"%'` → 0, `'%"tools":%'`
  → 0, `'%"tool_specs"%'` → 0, `'%"system"%'` → 0, `'%"prompt":%'` → 0.
  Positive control, same reader: `'%"tool_loop"%'` → 3616, `'%"tools_offered"%'`
  → 3616, `'%"prompt_tokens"%'` → 19632. B.2 rests on this.

---

## 1. B.1 — the four conditional counts

Prior = the most recent earlier promise turn **of the same session**. Pairs are
formed inside `session_id`, the identity column, and never across one.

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

| (R) | all sessions | bench19-speak excluded | `reachy` only |
|---|---|---|---|
| kept-after-kept | **63** | 56 | 50 |
| missed-after-kept | **26** | 20 | 18 |
| kept-after-missed | **26** | 20 | 18 |
| missed-after-missed | **41** | 17 | 15 |
| miss rate after a KEPT call | **29 %** (n=89) | 26 % (n=76) | 26 % (n=68) |
| miss rate after a MISS | **61 %** (n=67) | 46 % (n=37) | 45 % (n=33) |

First promise turn of its session, no prior: 8.

**Two routes.** `b1_promise.py` forms the pairs with a Python loop;
`b1_sql_rederive.py` forms them with the SQL `LAG` window function above. They
share only the predicate, which is imported rather than re-typed. **63 / 26 /
26 / 41 both ways, and both sub-splits identical.** The first-attempt result
agreed with the hypothesis under test and was re-derived before it left the
box.

### The independence assumption, stated — and then found to fail

The 2×2 is a lag-1 autocorrelation. Reading it as a conditional rate assumes
draws are exchangeable *given the prior turn's outcome*. The store denies it:

```
consecutive-miss runs (>= 3), by session          [python3 b1_promise.py]
  bench19-speak   12 misses  2026-09-12T04:32:14Z .. 04:58:47Z
  bench19-speak    9 misses  2026-09-12T04:59:35Z .. 05:01:13Z
  bench19-speak    4 misses  2026-09-12T04:31:14Z .. 04:31:45Z
  bench19-speak    3 misses  2026-09-12T04:26:54Z .. 04:27:27Z
  reachy           6 misses  2026-09-14T06:36:08Z .. 06:39:39Z
  reachy           5 misses  2026-09-23T08:07:09Z .. 08:16:34Z   (tonight)
  reachy-iv        3 misses  2026-09-18T21:43:46Z .. 2026-09-19T05:04:43Z
```

> ### FINDING 1 — the two largest miss runs are not Ryan's conversation
>
> **The 12-run and the 9-run of 2026-09-12 are in session `bench19-speak`, a
> synthetic replay harness, not the live conversation.** Their turn texts are
> near-duplicates replayed seconds apart (one promise sentence repeated with
> small variations). Pooling them with `reachy` is the pooling error the
> standing rules name; excluded, missed-after-missed falls 41 → 17 and the
> apparent lift halves.
>
> **Tonight's run of five is therefore the second-largest LIVE run in the
> store, after the six of 2026-09-14T06:36–06:39Z** — not the smallest of
> three, as the task brief and `item3-tool-turn-refutation.md` §4 both read it.

**The decisive test** (`b1_independence.py`). A burst is a maximal run of
promise turns in one session with gaps ≤ 10 min. Shuffle outcomes **inside each
burst**: every burst's own miss count is preserved, so all clustering and run
structure survives; only the order within a burst is randomised. If the prior
turn's content carries information, the observed lift must sit outside that
null.

| population | observed lift | null median | null 95th pct | p(null ≥ observed) |
|---|---|---|---|---|
| all sessions | 2.01 | 1.82 | 2.33 | **0.254** |
| bench19-speak excluded | 1.91 | 1.96 | 2.76 | **0.575** |
| `reachy` only | 2.00 | 2.10 | 2.93 | **0.601** |

20,000 draws, seed 20260923. Also: 20 % of lag-1 pairs sit inside a burst that
is purely all-miss or purely all-kept, and are `missed-after-missed` or
`kept-after-kept` **by construction**.

**Second route to the same verdict** (`b1_mh.py`) — a Mantel–Haenszel odds
ratio stratified by burst, no randomness involved. A burst whose turns all
missed, or all kept, contributes nothing, which is the point.

| | crude OR (pooled) | bursts carrying information | **MH OR (stratified)** |
|---|---|---|---|
| all sessions | 4.22 | 5 of 72 | **0.75** |
| bench19-speak excluded | 3.00 | 3 of 70 | **0.00** |
| `reachy` only | 3.33 | 3 of 53 | **0.00** |
| all sessions, 2-min burst gap | 4.36 | 5 of 96 | 0.91 |

Once the burst is held fixed the association is gone or reversed, and **only
3–5 bursts in the entire store carry any within-burst information at all.**

### Split (a) — thinking flag: degenerate, no contrast exists

**(X)** The flag is not in the store. Its only per-boot record is `brain.log`'s
own config line, added by commit `7ad98be9` on 2026-09-17. Across the whole
442 MB log: 45 boots `thinking off, thinking_token_budget 21`, and **one** boot
`thinking on`, 2026-09-17 22:27:57Z, replaced by `off` at 23:09:19Z.

| thinking | promise turns | kk / mk / km / mm | miss\|kept | miss\|miss |
|---|---|---|---|---|
| unrecorded (before the line existed) | 137 | 52 / 21 / 21 / 35 | 29 % | 62 % |
| off | 27 | 9 / 5 / 5 / 6 | 36 % | 55 % |
| **on** | **0** | — | — | — |

**No promise turn in the store ever ran with thinking on.** The 42-minute
window contains none — the nearest promise turns are 2026-09-17T21:08:57Z and
21:10:20Z, both before it. The split cannot discriminate. The 137 unrecorded
turns are **not** imputed as "off". Part C arm 4 is the only route to this
answer.

Incidentally this makes the model's own narration at 08:08:22Z — *"that's the
thinking models being down talking"* — **accurate about the configuration**.

### Split (b) — engine era (`b1_era.py`)

**(X) The era is a proxy.** The engine's own serve line is nowhere in the
store; the closest is `engine.root` + `max_model_len` as the brain probed them
at boot (`brain_started`).

| era | window | turns | base rate | kk/mk/km/mm | miss\|kept | miss\|miss |
|---|---|---|---|---|---|---|
| E0 — **no boot row exists** | 09-06 .. 09-13 | 98 | 54 % | 30/16/16/28 | 35 % (n=46) | 64 % (n=44) |
| E1 — `…7b719225…-fp8hybrid`, maxlen 131072 | 09-14 .. 09-20 | 58 | 69 % | 29/9/9/9 | 24 % (n=38) | 50 % (n=18) |
| E2–E5 — EXL3-K4.25, nvidia NVFP4, first `local-inference-lab` | 09-21 .. 09-22 | **0** | — | — | — | — |
| E6 — `local-inference-lab/…NVFP4`, maxlen 262144 | 09-23 only | 8 | **38 %** | 0/1/1/4 | n=1 | n=5 |

`brain_started` rows only begin at 2026-09-13T23:19:51Z, so **98 of 164 promise
turns predate any boot row** and have no recorded era. Three populated cells,
one with eight turns. The era split supports no conclusion; the only thing it
shows is the current era's eight turns sitting at 38 % against a 54–69 %
history, on a sample far too small to call.

### The candidate invariant — tested directly, and NOT to be added

`b1_invariant.py` tests the brief's proposed
`docs/rules/turn-latency-invariants.md` entry *without* the lag-1 pairing, so
the result does not inherit the pairing's confound. A bare promise = a promise
turn with `calls 0` still carried **(X)** verbatim in the history region at send
time (from `history_reseed.turns` against the turns appended since).

| | n | P(miss) |
|---|---|---|
| no bare promise in the region | 74 | **26 %** |
| ≥ 1 bare promise in the region | 86 | **57 %** |
| ≥ 2 bare promises in the region | 60 | 67 % |

> ### FINDING 2 — do NOT add the invariant "a bare promise in the history predicts the next miss"
>
> It holds in aggregate and is **falsified at both ends by tonight's own six
> turns**:
>
> | turn (R) | outcome (R) | bare promises carried in its region (X) |
> |---|---|---|
> | 04:26:05Z | **KEPT** | 0 |
> | 08:07:09Z | **MISSED** | **0** ← the run began on a clean history |
> | 08:07:44Z | MISSED | 1 |
> | 08:08:55Z | MISSED | 2 |
> | 08:10:07Z | MISSED | 3 |
> | 08:16:34Z | MISSED | 2 |
> | 08:23:35Z | **KEPT** | **3** ← the most loaded history of the night, and it called |
>
> The first miss had no bare promise to imitate. The recovery had three. The
> aggregate association is the same confound: the bare-promise count is a
> running tally *within* a burst, so it is mechanically higher inside a run of
> misses.

---

## 2. B.2 — the body diff

**(X) THE EXACT BODIES WERE NEVER RECORDED**, measured with a positive control
in §0. What follows is a reconstruction around a core of recorded
measurements, and every row says which it is. Full table: `python3
b2_bodies.py`.

### Which call wrote which column — read before comparing any two

Request 1 is aborted on six of the seven turns, so its usage block never
arrives. The `runs` row therefore carries **`ttft_ms` from request 1 beside
`prompt_tokens`/`cached_tokens` from the continuation.**
`prompt_tokens_per_burst` prints the split and makes it visible: the leading
`0` *is* the missing usage block. `rcd616dccf825` (08:08:55Z) is the one
exception — `requests 1, abort_used false` — so its 24,432 prompt / 24,000
cached genuinely describe the request that produced the promise and then
stopped.

| field | | 04:26:05 **KEPT** | 08:07:09 miss | 08:07:44 miss | 08:08:55 miss | 08:10:07 miss | 08:16:34 miss | 08:23:35 **KEPT** |
|---|---|---|---|---|---|---|---|---|
| `tools_offered` | (R) | 9 | 9 | 9 | 9 | 9 | 9 | 9 |
| `max_iterations` | (R) | 8 | 8 | 8 | 8 | 8 | 8 | 8 |
| `request1_max_tokens` | (R) | 512 | 512 | 512 | 512 | 512 | 512 | 512 |
| `trigger` / `n_present` | (R) | voice / 1 | voice / 1 | voice / 1 | voice / 1 | voice / 1 | voice / 1 | voice / 1 |
| `requests` | (R) | 2 | 2 | 2 | **1** | 2 | 2 | 2 |
| `abort_used` | (R) | true | true | true | **false** | true | true | true |
| `first_clause_tokens` | (R) | 27 | 19 | 19 | 15 | 27 | 29 | 17 |
| `prompt_tokens` | (R) | 29639 | 19712 | 21134 | **24432** | 27712 | 21326 | 20154 |
| `cached_tokens` | (R) | 27200 | 19200 | 20800 | 24000 | 27200 | 20800 | 19200 |
| `completion_tokens` | (R) | 308 | 10 | 10 | 15 | 1 | 1 | 152 |
| `prompt_tokens_per_burst` | (R) | [0, 27710] | [0, 19712] | [0, 21134] | **[24432]** | [0, 27712] | [0, 21326] | [0, 19639] |
| `ttft_ms` (request 1) | (R) | 2600 | 645 | 604 | 500 | 605 | 536 | 652 |
| `recall` hits / chars | (R) | 4 / 691 | 6 / 596 | **0 / 0** | 3 / 357 | 4 / 558 | 6 / 523 | 3 / 335 |
| `iterations` / `calls` | (R) | 2 / 2 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1 / 1 |
| boot commit | (X) | `e0be9bbd` | `2f6e0f73` | `2f6e0f73` | `2f6e0f73` | `2f6e0f73` | `2f6e0f73` | `2f6e0f73` |
| history region, turns | (X) | **26** | 9 | 11 | 15 | 19 | 12 | 16 |
| history region, blocks | (X) | 7 | 2 | 3 | 5 | 7 | 3 | 2 |
| history region, prefix tokens | (X) | 27200 | 19200 | 20800 | 24000 | 27200 | 20800 | 19200 |
| summary head adopted at boot | (X) | **none** | 41 turns / 577 ch | 41 / 577 | 41 / 577 | 41 / 577 | 41 / 577 | 54 / 630 |

### What is identical, and on what evidence

**(X)** The boot config lines of the 04:15:59Z boot (`e0be9bbd`, the KEPT
turn's boot) and the 08:05:13Z boot (`2f6e0f73`, the misses' boot) are
byte-identical, read with `logwin.py`:

```
tools: 5 core families registered (camera, deep_think, enrolment, memory, web),
       8 tool(s): camera, deep_think, enrol_face, mark_moment, note_curiosity,
       remember_fact, web_fetch, web_search      + the rest family = 9
context: prefix aligned 13019 -> 16000 tokens (+2981 padding, 10 block(s) of
         1600, block size from env, 9 tool(s) counted)
turn: thinking off, thinking_token_budget 21
turn: decode_pacing=first_clause_hold (request 1 40 tokens, abort on,
      hold 4.0 s max, release event)
history: per-turn sealing armed (layout=per_turn, ceiling 8 turn(s))
```

and

```
git diff --stat e0be9bbd 2f6e0f73 -- brain/src/brain/turn/ brain/src/brain/context/ \
                                     brain/src/brain/tools/ brain/src/brain/model_gateway/
# empty
```

**Sampling is not sent at all.** The turn path builds
`TurnRequest(tier, priority, deadline_s, thinking, thinking_budget, messages,
tools, max_tokens, [continue_final_message], tags)` at `engine.py:3446` and
`:3473` — `temperature` is an optional field the turn path never sets, and
`gateway.py:1089` only writes `body["temperature"]` when it is not None. The
engine's own defaults applied, identically, to all seven.

**So system prompt bytes, tools list, thinking flag, sampling and `max_tokens`
were identical across the kept 04:26:05Z turn and all five misses, by
construction.**

### What actually differs

1. **History length** (X), the largest difference. The kept 04:26:05Z turn
   carried the **longest** history of the seven (26 turns, 7 blocks, 27,200
   prefix tokens); the first miss carried the **shortest** (9 turns).
2. **History shape** (X). The 04:15:59Z boot rebuilt the region with no summary
   head; the 08:05:13Z and 08:18:56Z boots opened with one (`adopted the
   persisted summary`, 41 turns / 577 chars and 54 turns / 630 chars). **This
   does not separate kept from missed** — the 08:23:35Z turn that *called* also
   carried a summary head.
3. **The recall block** (R). 08:07:44Z is the only one of the seven with
   `hits 0, chars 0` — an empty recall section in the volatile tail. It is also
   the turn whose spoken text is **byte-identical** to 08:07:09Z's, from a
   prompt 1,422 tokens longer.
4. **The opening words of the last three assistant turns** (X: reconstructed
   from `turns`, which is what the region is built from):

```
04:26:05 KEPT  : "[EMOTION:angry] Because you've been walking in…"
                 "[EMOTION:angry] Because \"world matters…"
                 "[EMOTION:thinking] Nobody's actually looking…"
08:07:09 miss  : "[EMOTION:thinking] It's past midnight and the…"
                 "I'll try putting a name on this face…"
                 "[EMOTION:sleepy] I was dozing at the desk…"          <- NO bare promise
08:07:44 miss  : "I'll try putting a name on this face…"
                 "[EMOTION:sleepy] I was dozing…"
                 "Give me a sec — I want to get the actual detai…"
08:08:55 miss  : "Give me a sec —…" / "Give me a sec —…"
                 "[EMOTION:thinking] They are, but I can see how…"
08:10:07 miss  : "[EMOTION:thinking] They are, but…"
                 "Give me a sec — let me actually pull it rather…"
                 "[EMOTION:thinking] Honestly? Not much that's m…"
08:16:34 miss  : "Give me a sec — let me actually go look rather…"
                 "We already did golf at midnight — twice…"
                 "[EMOTION:confused] Both are true, and they're…"
08:23:35 KEPT  : "[EMOTION:confused] Both are true…"
                 "[EMOTION:thinking] Let me look at what's actua…"     <- a bare promise
                 "[EMOTION:curious] [LOOK:ryan] It's one in the…"         and it CALLED
```

The question shapes that drew these seven replies, without Ryan's words: a
question about a named person's earlier response; a follow-up asking whether
the lookup happened; an observation that the tool calls seem broken; a request
to look up election news; a question about what the robot would remember
having said; a question about a conversation log the robot had not consulted;
a question about the previous day; and a second request for the same election
news. Six of the seven are lookup questions; the 08:23:35Z recovery is the
same question as the 08:08:55Z miss, asked again.

### What the reconstruction cannot close

The per-turn `system_context` directive (`brain/src/brain/turn/turns.py:34` —
"a model-visible per-turn directive, **never persisted**") is a real body field
that varies per turn and is **permanently unrecoverable** for all seven. No
amount of querying closes that gap.

---

## 3. Verdict

**Self-imitation is not supported by the conditional rate, and the conditional
rate cannot test it.**

- The raw 2×2 lift (29 % → 61 %) is entirely inside the run structure:
  indistinguishable from a within-burst null (p = 0.25 / 0.58 / 0.60), and the
  burst-stratified odds ratio collapses 4.22 → 0.75 (0.00 off the bench
  harness). Only 3–5 bursts in the store carry any within-burst information,
  so the store does not contain the contrast the question needs.
- The direction of the aggregate association remains consistent with
  self-imitation, and nothing here rules it out. This measurement is ruled out
  as evidence for it. **Part C arm 1 is the only test that can decide it, and
  it should be run.**
- The proposed invariant is falsified at both ends by tonight's six turns and
  must not be added to `docs/rules/turn-latency-invariants.md`.

## 4. What could not be established

- The brief's 144 / 134 / 72 predicate — not recorded, not reproducible, not
  nested with this one.
- The thinking split: no promise turn in the store ever ran with thinking on;
  the flag is unrecorded before 2026-09-17T22:27:57Z. Part C arm 4 only.
- Engine era before 2026-09-13T23:19:51Z (98 of 164 turns): no `brain_started`
  row exists. Eras E2–E5 contain no promise turn at all.
- The request bodies: never recorded; the `system_context` directive is
  permanently unrecoverable.
- Whether `iterations 0` means the model never asked or the loop was stopped
  from asking. That is Part A's field, still missing.

## 5. Files

| file | what it is |
|---|---|
| `README.md` | this file |
| `promise-turns.csv` | **the run-id list** — 173 promise turns, outcome, session, run_id, promise sentence |
| `b1_promise.py` | the predicate, the population, the four counts, the splits, the runs; `--csv` writes the list |
| `b1_sql_rederive.py` | route 2 in SQL (`LAG`), the 428/40 control, the zero-belief checks |
| `b1_independence.py` | the within-burst permutation test |
| `b1_mh.py` | the burst-stratified Mantel–Haenszel odds ratio |
| `b1_invariant.py` | the candidate invariant, tested directly |
| `b1_era.py` | split (b), engine era |
| `b2_bodies.py` | the B.2 field-by-field table, (R)/(X) labelled |
| `logwin.py` | bounded binary-search window reader for the 442 MB `brain.log`, pages returned with `POSIX_FADV_DONTNEED` |
