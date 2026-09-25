# Task 51: the transcript's duplicates, and speech before a tool call

**Box:** gx10-1. **Raw:** `bench/51/gx10-1/`. **Opened** 2026-09-19 20:2xZ.
**Two reads. Nothing is changed by this task.**

## What Ryan said, verbatim

> *"I'm seeing duplications in the transcript. It could be a UI issue, but the
> timestamps are different on some. I'm also noticing that the TTS doesn't seem
> to fire when the robot is using tools. A behavior we had in the original robot
> is the text would be spoken, such as "[EMOTION:thinking] Looking. [LOOK:ryan]"
> before or at the same time as a tool was called like the camera fetch. That's
> not happening, and I see the text appear in the UI's transcript long before it
> starts talking when any tool is used."*

---

# Part A — the duplicates: three sources, and only one is task 48's

**Two claims I made before this read were wrong, and both are corrected here.**

## What the console actually renders

**Backfill**: `console/index.html:642` → `GET /api/turns?limit=30`
(`console/api.py:936-947`). Its `where` accepts **only** `session` and `since`;
order `id desc`. **There is no role, state, run or outcome filter.**

**Live**: four handlers all append to the same box via `addTurn`
(`index.html:536-548`) — `turn`, `frame`, `assistant_delta`, `run_state`. The
dedupe is `if (row.id && seen.has(key))` (`:538`). **It has an `id` and nothing
else.**

## The three sources

1. **Task 48's merge fragments** — 4 rows, 4 ids, **4 legitimate `turn` events.**
2. **The `user_message` frame against the `turns` row.** `engine.py:2276-2292`
   emits `frames.user_message` for every turn with text; the console republishes
   it as `frame` and `index.html:632` adds it **with no `id`**, so the dedupe at
   `:538` **never fires**. **Every user utterance is drawn twice, with two
   different stamps** — the event's and the row's.
3. **The assistant's streamed node against its row.** `_finalize` persists the
   row (`engine.py:3944`) **before** the terminal frame (`:3963`), so the `turn`
   event lands first and **the live node is never removed** (`:615` clears only
   the `live` class). **Every assistant reply is drawn twice.**

> **So the 19:56:34 utterance is 4 rows but about 8 bubbles — and sources 2 and
> 3 predate task 48 entirely.**

**CORRECTION.** I reported to the planning session that *"the duplicates are
ours, from tonight."* **That is wrong.** Task 48 adds fragments; **the
duplication Ryan describes — every utterance drawn twice with different
timestamps — is older, and is pure console work.** I attributed a user-visible
bug to my own change without checking whether it predated it, **which is the same
error as results 46 Part R.2**, in the opposite direction.

## The aborted-assistant half — my premise was also wrong

I claimed the assistant rows of superseded runs persist. **They do not.**
`_finalize` **skips** the assistant row for a merge abort
(`engine.py:3941-3943`), **and it worked: all 8 merge aborts tonight wrote zero
assistant rows.**

The rows I pointed at (6786, 6793, 6795) are **`why=barge_in`** — **replies Ryan
spoke over**, not superseded ones. **A different thing, correctly persisted**,
and arguably what a transcript should show.

**What would let the console tell**: `speech_outcome` — tonight `spoken` 11,
`cancelled` 4 — already on the row and indexed. **Cost**: it is written
asynchronously after the audio ends, so it is **NULL when the SSE `turn` event
fires** — usable for the backfill, not the live path — **and it would also hide
partially-heard replies, which he did hear.**

## What else reads these rows — removing one is not cheap

* **The assembled prompt**: `context/history.py:1817-1825` — **each fragment
  becomes its own user entry with no reply**, so the prompt carries the utterance
  four times.
* **`turns_fts`**: one query for *"watery"* returns **7 rows** for that utterance.
* **Embeddings/recall**: `recall.py:459,533,606` — **could not be read** (`no
  such module: vec0` under plain sqlite3). **Unverified, not absent.**
* Plus `mind_loop/deliver.py`, `residents.py`, `turn/gates.py`,
  `console/mind_views.py`, `speech_outcome.py`.

## Options, unchosen

**A — the console hides fragments.** Nothing on the `turns` row carries it
(`schema.sql:41-65`). What is joinable is `turns.run_id` → a merge fragment's run
ends `ABORTED`, and the console already holds a `runs` map. **Cost**: `runs` has
**no reason column**, so ABORTED cannot be split from barge-in **on reload**;
live it can, because the `run_state` frame carries `reason`
(`body/frames.py:89-91`) **and the console discards it today.**

**B — the store marks them.** `supersedes_run_id` is **not** a `turns` column and
is not populated — it lives on the in-memory `Turn` and in the `turn_merged`
ledger row. `brain-core.md:162-163` records RRRobot's `revise_user_turn`, and
**this brain does not implement it**: `_persist_user_turn` appends a row per
fragment. **A column is expensive** — `turns` is append-only and the migration
rule makes it a full rebuild, a trade `engine.py:4139-4147` already refused once.

**And fixing sources 2 and 3 is pure console work and costs nothing.**

---

# Part B — speech before a tool call

## The old app's rule, with its source

**Prompt**: `RRRobot workspace-engines/AGENTS.md:165` — *"Before any tool call
that may take more than ~1s … always emit one short line of visible text
first"*, elaborated at `TOOLS.md:91-96`. **Engine**:
`RRRobot brain/reachyd/turn/engine.py:1279-1287` — on `tool_call`, *"flush it as
speech NOW and drop to pass-through — so the preamble shows BEFORE the ⚙ chip."*

**Hexapod carries the code half verbatim** (`brain-core.md:91-92`,
`tools.md:66,71`) and the prompt half as one line (`tools.md:79`).

## This brain does NOT hold pre-tool text

`engine.py:3094-3131`: deltas go straight out; the tool branch **flushes the head
as speech first** — RRRobot's rule, ported and working. **No branch anywhere
gates speech on tool completion.**

> **So Ryan's diagnosis — "the TTS doesn't seem to fire when the robot is using
> tools" — is right about the symptom and the cause is downstream: the cutter's
> release.**

## The measurement

`r8e90d718c26f`, a 33-character question of his asking what he is doing —
**the verbatim quote reduced to its shape on 2026-09-24**, because a live
voice turn is his conversation and the privacy rule keeps its LENGTH, not its
words (his rulings and authorisations to this session stay verbatim; the
distinction is who the sentence was addressed to) — one `camera` call:

| event | from first delta |
|---|---|
| first assistant delta | 0 |
| request 1 ends `tool_calls` | +2,285 ms |
| camera ends (3,421 ms) | +5,710 ms |
| request 2 first token | +6,530 ms |
| **`first_clause`** | **+7,417 ms** |
| **`first_audio`** | **+7,988 ms** |

**Against ten non-tool turns the same half hour: `first_clause` 418–1,017 ms,
`first_audio` 989–1,639 ms.** The tool turn is **7.3× the worst non-tool
`first_clause`**, and the afternoon's tool turn repeats it at 7,133 / 7,705 ms.
**n=2 tool turns, both ≈7.1–7.4 s.**

**So "long before it starts talking" is ≈8.0 s, against ≈1.0–1.6 s.**

**The finding is in `tts_trace` clause 0**: text *"Looking. \n\n Sitting at the
desk, headphones on,"*, **`emit_reason: "forced"`** — **the cutter never took the
boundary after "Looking."** It released at the **70-char ceiling**
(`FIRST_CUT_MAX_CHARS`, `tts.py:127`), **reached only after the tool returned.**

Prior, results 12 Part E: *"a tool turn costs about four times the first audio…
20.206 s against 5.081 s."* **The ratio holds; the absolute numbers are 2.5×
better.**

## Candidates, unchosen

1. **The head-release hook is unreachable on a tool turn.**
   `ClauseCutter.head_end()` (`tts.py:986-1011`) exists **exactly** to speak a
   held clause 0 when request 1 ends. Its only trigger is
   `progress.note_head_end()`, called **inside the decode-hold loop**
   (`engine.py:3052`). Every non-tool turn shows `requests: 2`,
   `hold_release: audio_sent`; **both tool turns show `requests: 1, hold_s: 0.0,
   hold_release: ""`** — request 1 ended in `tool_calls` and went to
   `_tool_loop`, **so the hold never armed and `head_end` was never called.** A
   rule that cannot be exercised on the tool path.
2. **Why the boundary after "Looking." did not fire at all is NOT established.**
   `first_min_chars` is 0 by default, so `_first_boundary` **should** have taken
   the period; `emit_reason: forced` says it did not. **Unresolved — and this is
   the one to probe before building anything.**
3. `_speak_placeholder` fires only at `run.seq == 0` and was **correctly**
   skipped. Not a fix.
4. **Prompt-side**: `TOOLS.md:91-96`'s elaboration is not carried. A longer
   placeholder would clear the ceiling sooner — **a workaround, not the fix.**

## What must not be quoted from task 51

* **"The duplicates are task 48's."** One of three sources is; the other two are
  older and are console-side.
* **"Superseded replies persist."** They do not; the rows seen were barge-ins.
* **Candidate 1 as the cause.** It explains why the *rescue* never fires, not why
  the *boundary* was missed.

# Part C — the confirmation read on live turns, after the 21:34 publish

**Read-only, `sqlite3 -readonly`, 2026-09-19, store state as of 23:53:50Z.**
The brain was restarted at **21:34:11.042Z** (`select key, ts, updated_at, writer
from state where updated_at>='2026-09-19T21:33:00Z' and
updated_at<='2026-09-19T21:36:00Z'` → `schema_version | … |
2026-09-19T21:34:11.042Z | brain.store.migrate`), publishing the fix. The twelve
turns of **22:07:17.366Z–22:13:17.858Z** are the first live turns under it.
Every number sits beside the query that produced it.

## The sign flip — the single sharpest result in the read

`_record_tool_call`'s docstring states the row is written **after** the call with
`ms` the duration, so the call's start is `ts − ms`. Pairing that against
`tts_trace.t0_ts` and `chunks[0][3]` (`t_sent_to_pi_ms`), computed in SQL rather
than by hand:

| run | tool | tool ran | audio out | **vs tool END** |
|---|---|---|---|---|
| r18b6003fefdc | camera | 01:50:23.688→:26.070 | 01:50:27.739 | **+1,668.9 ms** |
| r84b0906dedf8 | camera | 02:05:52.235→:54.946 | 02:05:56.863 | **+1,916.8 ms** |
| r7bb24dc30c35 | camera | 04:16:15.937→:19.664 | 04:16:22.013 | **+2,348.9 ms** |
| r072ef92dc700 | camera | 16:21:06.010→:10.029 | 16:21:11.376 | **+1,347.3 ms** |
| r8e90d718c26f | camera | 20:13:18.667→:22.088 | 20:13:24.368 | **+2,280.3 ms** |
| **rae32c07b673c** | **web_search** | **22:08:08.013→:09.069** | **22:08:08.597** | **−472.3 ms** |

**n = 5 before the publish, n = 1 after.** Every pre-fix tool turn put its first
audio on the wire **after** the tool had already returned, by 1.3–2.3 s. The one
post-fix tool turn put it on the wire **472 ms before the tool returned** — and
`tts_trace.t0_ts` for that run is `2026-09-19T22:08:08.013Z`, **the same
millisecond the tool call began**. The head was handed to the TTS as the tool
was dispatched, which is precisely what `_release_head_before_tools` exists to
do.

The pacing rows either side (`select … where event='decode_pacing' and run_id
in (…)`):

```
r8e90d718c26f  req=1 head_end=0 hold_s=0.0 hold_release=""  fc_chars=41 fc_spoken=8
rae32c07b673c  req=1 head_end=1 hold_s=0.0 hold_release=""  fc_chars=30 fc_spoken=28
```

Same path — `requests: 1`, hold never armed — and `head_end` flipped `false` →
`true`. Nothing else about the path changed.

## The clause texts are the mechanism

`select json_extract(json,'$.clauses[0].emit_reason'), …chars, …text from ledger
where event='tts_trace' and run_id in (…)`:

```
r8e90d718c26f  forced/47ch    "Looking. \n\n Sitting at the desk, headphones on,"
r18b6003fefdc  boundary/56ch  "Let me go look.\n\n Checked. No chicken anywhere in frame,"
r84b0906dedf8  boundary/65ch  "Let me look.\n\n Not the chicken, nothing cooked anywhere in frame."
rae32c07b673c  head_end/28ch  "One moment, looking that up."
```

**Pre-fix, clause 0 is welded across the tool call.** `"Looking."` is 8 spoken
characters, `"Let me go look."` is 15, `"Let me look."` is 12 — all under the
floor, so the cutter held them, and the clause only reached a boundary or the
ceiling once the **continuation** streamed, i.e. *after* the tool returned. The
preamble and the answer went out as one clause. That is the defect, visible as
text.

**Post-fix, clause 0 stands alone** — `"One moment, looking that up."`, and
clause 1 is `"Right."`, the post-tool opener. The two are no longer welded.

**And the 28 characters are themselves the proof of the floor.** That clause ends
in a full stop. A cutter with no floor would have emitted it at its own
boundary; instead it was *held* until `head_end` released it. **A clause being
withheld at its own sentence mark is row-level evidence it was under the
spoken-character floor** (`pacing.first_clause_min_chars` — 37 at
`BRAIN_FIRST_CLAUSE_MIN_S=2.0`, by the affine fit documented on that property).
This also bears on Part B candidate 2's open question — why the boundary after
`"Looking."` never fired — since `first_cut_min_chars` returns
`max(session_min_chars, first_clause_min_chars)`, a set knob makes the effective
floor 37 rather than 0. **Consistent with, not proof of:** confirming it needs
the live value of `BRAIN_FIRST_CLAUSE_MIN_S`, which lives in
`/home/ryan/.config/hexapod/*.env` and which this read is not permitted to open.
**Candidate 2 stays open.**

## `first_audio`, measured from the FIRST DELTA

**The 8.0 s figure is not used here and must not be reused.** It came from a
different instrument generation; comparing a number from one marks schema
against another is the mistake this section exists to avoid. The measurement
below is `turn_marks.marks_ms.first_audio − …first_delta`, both fields from the
same row, so the subtraction is internally consistent whatever the anchor.

`select json_extract(json,'$.run_id'), json_extract(json,'$.marks_ms') from
ledger where source='gateway' and event='turn_marks' and …`:

| run | tools | first_delta | first_audio | **Δ** |
|---|---|---|---|---|
| rc00cae65463b | 0 | 0.100 | 1613.667 | **1,613.6 ms** |
| rc53bbf74a6c2 | 0 | 0.075 | 1295.445 | **1,295.4 ms** |
| rae32c07b673c | 1 `web_search` | 0.085 | 2804.405 | **2,804.3 ms** |
| r0eb738bfb2b5 | 0 | 0.043 | 1098.402 | **1,098.4 ms** |
| r619662248865 | 0 | 0.065 | 1393.535 | **1,393.5 ms** |
| r1328d5e182f7 | 2 `web_search`,`web_fetch` | 0.053 | 1098.940 | **1,098.9 ms** |

**Pre-fix comparator, same field, same run:** `r8e90d718c26f` → `first_delta
0.095`, `first_audio 7988.003` → **7,987.9 ms**. The tool turn that used to cost
**~8.0 s** to first audio now costs **2.80 s**, and the other tool turn of the
night costs **1.10 s**.

## The no-op, which matters as much as the success

The second tool turn, **`r1328d5e182f7`** (two calls, `web_search` then
`web_fetch`), reads `req=2 head_end=0 hold_s=0.552 hold_release="audio_sent"`.

**`head_end: false` is correct here, not a failure.** Request 1 was aborted at a
clause boundary, and clause 0 — `"Let me check what's happening in Sidney
today."`, **46 characters, `emit_reason: boundary`** — was already **above** the
floor and already out. `note_head_end()` had nothing pending and returned `[]`.
This is the "no-op by construction" the docstring promises: a head at or above
the floor is untouched.

The ordering confirms it independently: `web_search` started **22:13:03.640**
(`tool_calls` ts 22:13:06.276, ms 2636) and chunk 0 reached the Pi at
`t0 22:13:00.557 + 597.523 ms =` **22:13:01.155** — **2,485 ms before the tool
even started.**

**So: zero turns in the twelve where the head did not go out before the tool.**
Two tool turns, two different mechanisms (`head_end` release, and an ordinary
boundary), both with the head out first.

## Three limits, stated as limits

**1. The live non-tool sample is 5 turns / 17 clauses against the fixture's
10 / 30.** `with tr as (… event='tts_trace' … session_id='reachy' …), tc as
(select run_id,count(*) n from tool_calls group by run_id) select case when
tr.ts<'2026-09-19T21:34:11Z' then 'before' else 'after' end, count(*), sum(c) …
where coalesce(tc.n,0)=0 group by 1` → **before: 115 turns / 367 clauses;
after: 5 turns / 17 clauses.** Clause-0 reasons in the after-era: `forced` 2,
`boundary` 1, `head_end` 1, `end_of_stream` 1 — the same repertoire as the 115
before it, nothing new and nothing missing that five turns could reveal. First
audio, non-tool, `Δ>0`: **before n=102, min 352.2 / mean 1469.4 / max 8103.8 ms;
after n=5, min 1098.4 / mean 1534.0 / max 2269.0 ms**, all inside the prior
range.

No non-tool turn shows the misfire signature — `head_end: true` with
`requests: 1, hold_s: 0.0` on a turn with no tool call. The one post-restart
non-tool `head_end` (`rc53bbf74a6c2`) reads `requests: 2, hold_s: 0.577`, i.e.
the pre-existing hold path (task 32, `engine.py:3105`), not this fix. The gate
`if not run.pending_tool_calls: return` held.

**Five turns are consistent with the fixture; they do not replace it.** What
would settle it: the next 10+ non-tool live turns, or re-running the offline
fixture against the deployed commit. **This sample grew under this very read** —
turn 6830 (`rda8906116abd`, 23:49:20.276Z, the arrival-wake *"Hey again."*,
`req=1 head_end=0 hold_s=0.0`, clause 0 `end_of_stream`/10ch) landed mid-analysis
and moved the count from 4/16 to 5/17. **Re-run these queries rather than quoting
the table; it is still moving.**

**2. The console fix is necessary-not-sufficient from a store.** `select run_id,
role, count(*) from turns where session_id='reachy' and
ts>='2026-09-19T22:00:00Z' and ts<='2026-09-19T22:20:00Z' group by run_id, role`
→ **twelve groups, `count = 1` in every one**: six utterances → six user rows,
six replies → six assistant rows, `merged_fragments: 0` throughout, and no
duplicate text (`… group by text having count(*)>1` → empty; **control**, same
form over all sessions and all time → `reachy|2026-09-06|"Mother dear father, do
you hear me?"|20` and seven more, so the query does find duplicates when they
exist).

**But the console is a browser and a row is not a rendered bubble.** Both fixed
sources were console-side and left **no store trace whatever**: source 2, the
id-less `user_message` frame, never wrote a row — it was a websocket frame the
old `frame` handler passed to `addTurn`, so the store looks identical before and
after; source 3 is a DOM node left beside the persisted row, and
`_finalize` persisting before the terminal frame is visible in the code, not in
the data. **Nothing in these twelve rows can distinguish a browser drawing one
bubble from one drawing two.** What settles it: the quickjs harness in
`tests/contract/test_console_spa.py`, or counting rendered `.turn` nodes in the
console for turn_seq 5497–5508. **Neither was run here** — no pytest, and the
browser was not touched.

> **DATED CORRECTION, 2026-09-25 (task 111 A.1): THE HARNESS IS NOT IN
> `tests/`, AND NOTHING IN `tests/` DOES WHAT THIS SENTENCE PROMISES.** The
> sentence above is kept; the citation in it is wrong and would send a reader
> to a file that cannot settle the question.
>
> The quickjs harness is **`bench/51/gx10-1/console/check_transcript.py`**
> (with its browser stand-in `bench/51/gx10-1/console/shim.js`). It cuts the
> bundle's own `<script>` out of `console/index.html` and evaluates it under
> quickjs, and it runs as
> `uv run --with quickjs --project brain python bench/51/gx10-1/console/check_transcript.py`
> — a `--with` overlay, not a suite test, because `quickjs` is not a
> workspace dependency.
>
> `tests/contract/test_console_spa.py:129-135` asserts on the bundle's script
> with `re` only: it parses nothing and evaluates nothing, so it cannot
> distinguish one rendered bubble from two.
>
> **How this was established**, 2026-09-25 at HEAD `39458ba3`: `grep -rn
> quickjs tests/` returns nothing; `git log -S'quickjs' -- tests/` is empty
> (the string has never been in `tests/`); the only occurrences of `quickjs`
> in the tree are `bench/51/gx10-1/console/check_transcript.py`, this file,
> `docs/results/111-phase-5-carried-items.md`, `docs/tasks/111-phase-5-closure.md`
> and `docs/HANDOFF-PLANNING-SESSION.md`.
>
> The unbuilt half is the standing item: a JS syntax check in `make test` plus
> a real browser engine is Phase 4 next-slice item 13 of 2026-09-15, still
> open both halves (`Makefile:50-52` is lint then pytest, no JS parse), and
> `4ba62c99` on 2026-09-25 fixed a second console-dead-on-load bug that Ryan
> found in his own browser with every test green.

**3. `align.py` is unconfirmable from these rows at all.** `git show --stat
0837e02` → `brain/src/brain/context/align.py` plus two test files; the change is
to `metrics_totals` / `prefix_cache_totals`, the vLLM `/metrics` scrape.
`grep -rn "prefix_cache_totals|metrics_totals" --include=*.py` outside tests and
align.py → only `brain/src/brain/app.py:2151/2325/2342` and
`brain/src/brain/context/warm_loop.py:434/437`. **Nothing on the turn path calls
it, and it writes no ledger row of its own.** The most the twelve turns say is
an absence of damage: `history_reseed` fired 8 times in the window with
`prefix_tokens_after` climbing 16800 → 20800 and `dropped: 0`, and
`runs.cached_tokens` rose 16000 → 20000 at ttft 480–976 ms. **That is not a
confirmation.** Confirming 0837e02 needs a `/metrics` scrape count on gx10-2,
which this read did not touch.

## What must not be quoted from Part C

* **"First audio on tool turns is 2.8 s now."** n=1. The sign flip is
  unambiguous; the magnitude is one observation against five.
* **"The 8.0 s figure improved to 2.8 s."** Different instrument generations.
  The comparison that holds is 7,987.9 ms → 2,804.3 ms on the **same** field of
  the **same** row schema, which is what the table above uses.
* **"`head_end: false` means the fix failed."** On `r1328d5e182f7` it means the
  head was already out, 2,485 ms before the tool started.
* **"The regression fixture is confirmed live."** 5 turns / 17 clauses against
  10 / 30.
* **"The console duplicates are fixed."** The store supports the necessary
  condition only; the sufficient one is a rendered-node count.
