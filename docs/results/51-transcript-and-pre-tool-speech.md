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

`r8e90d718c26f`, *"What am I doing right now, Rich?"*, one `camera` call:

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
