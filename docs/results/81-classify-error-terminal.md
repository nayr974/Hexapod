# Results 81: a broken terminal is a fact `classify` reads, not a word in the reason

Box: **gx10-1** (DGX Spark, Ubuntu 24.04 arm64). Change at `a107e6d3`; all
source line numbers below were opened and checked at HEAD `1f5c4644`, where
`driven.py` and `speech_outcome.py` are **byte-identical to `a107e6d3`**
(`git diff a107e6d3..HEAD -- brain/ body/` is empty). Written
**2026-09-24T04:50Z** (`date -u`, this box), recording work done 2026-09-23/24.

This file exists because a result that lives only in a commit message is not a
record (CLAUDE.md). Task 81's findings were in `a107e6d3`'s message and in
`tests/rules/test_speech_outcome.py`; this is the record.

**Five citations in the tree were wrong when checked for this file.** They are
named in §8, not silently fixed — two of them are in task 81's own test file
and one is in its own docstring.

---

**What this file establishes.** `speech_outcome.classify` decided a reply's
outcome by matching `CANCEL_MARKERS` as a **substring of a free-text reason
string**. `"error"` is not in that tuple, so a reply whose run ended `error`
and which **made no sound at all** came out `'spoken'` — recorded in the
corpus as having been spoken in full.

Task 79 found it and left it in the tree for a ruling (results 79 §6.1). Task
79 also had to keep its broken-terminal write **above** the sink loop for
exactly this reason: the moment that write was deferred with the rest, the
mask lifted and the test read `'spoken'`.

**The fault is larger than "an ordering accident", and that is the part to get
right.** Results 79 §6.1 said it was masked "only by a race that `note_run_end`
happens to win". Both `note_run_end` calls in `driven.py` sit inside
`if not self.audio_open`, so the masking covers **only the arm where audio has
not opened**. Once `audio.start` is out, the observer writes nothing at the
terminal and the speaking socket is the only writer — and its path ends in
`classify`. That arm is **unmasked, live and reachable today**. An ordering
accident *plus* a live hole.

The fix passes the run's **terminal** to `classify` as a fact, keyed on the run
it belongs to. It adds no outcome value, because the vocabulary is a CHECK
constraint on a live table and the four values already answer the only question
the readers ask.

---

## 1. The fault

`brain/src/brain/mind_loop/speech_outcome.py:83`:

```python
CANCEL_MARKERS = ("cancel", "abort", "barge", "closed", "interrupt")
```

Before `a107e6d3`, `classify`'s body was:

```python
if not audio_started and emitted_chars <= 0:
    return "silent"
ended_early = any(marker in (why or "").lower() for marker in CANCEL_MARKERS)
if not ended_early:
    return "spoken"
return "cut" if spoken_chars > 0 else "cancelled"
```

`why` is a **free-text reason string**. `"error"` is not a member of
`CANCEL_MARKERS` and is not a substring of any member, so a reply that had
emitted text, whose run ended `error`, and of which not one PCM frame went out
took the `not ended_early` branch and was written **`'spoken'`**.

The live write for that reply is:

```
session.py:4031  if state in ("aborted", "error"):
session.py:4032      await self._cancel_tts(notify=True, reason=state)
session.py:3476      self._note_audio(False, reason)
session.py:1195      self._observer.note_audio(False, why, run_id=..., ...)
driven.py:305        RECORDER.note_audio(self, open_, why or ..., run_id=..., ...)
                     -> _write -> classify(why="error", ...)
```

`classify` sees `why="error"` and matches nothing.

## 2. The unmasked arm — why this is a live hole, not only an ordering accident

Verified in `brain/src/brain/gateway_voice/driven.py` at `1f5c4644`:

| line | what is there |
|---|---|
| `:361` | `broken = is_broken_terminal(self.done)` |
| `:370` | `RECORDER.note_terminal(self, self.done, run_id=str(run_id))` — task 81's addition; **writes nothing** |
| `:383` | `if not self.audio_open:` — guard |
| `:392` | `if broken:` |
| `:403` | `RECORDER.note_run_end(self, self.done, run_id=str(run_id))` — task 79's above-the-loop write |
| `:404-405` | the sink loop, `await sink.on_run_end(self.done)` |
| `:444` | `if not self.audio_open and not broken and self._pending_speech() is False:` — guard |
| `:445` | `RECORDER.note_run_end(self, self.done, run_id=str(run_id))` |

**Both** `note_run_end` calls (`:403`, `:445`) are inside a condition that
requires `not self.audio_open`. So:

* **`audio_open` False** — the observer writes first, `_write`'s `no_audio`
  branch (`speech_outcome.py:469-473`) decides `cancelled` against `silent`
  directly from `is_broken_terminal(terminal)` and never calls `classify` at
  all; ruling 2's `marked` flag then makes the socket's later write a no-op.
  **This arm never had the fault.** It is the mask.
* **`audio_open` True** — neither `:403` nor `:445` fires. The observer writes
  **nothing** at the terminal. The speaking socket's
  `_cancel_tts(reason=state)` → `_note_audio(False, reason)` is the **only**
  writer, and that path ends in `classify`. **This arm was the fault, and it is
  the live one**: a reply is `audio_open` True exactly when it is being spoken,
  which is the normal case for a driven reply that gets far enough to hit an
  engine `error`.

`driven.py:362-369` and `speech_outcome.py:330-334` both now say this in the
source, so the next reader does not have to re-derive it.

The predicate is asserted rather than described:
`tests/rules/test_speech_outcome.py:1196-1197` opens audio and then asserts
`observer.audio_open` with the message *"this test is about the arm
`audio_open` guards out"*, and `:1199-1201` asserts the column is still NULL
after the terminal frame — *"nothing in the terminal branch may write here —
the socket's own write is the one under test"*.

## 3. The design came from the schema, not from preference

The outcome vocabulary is a **CHECK constraint**, not a convention. All three
were opened for this file:

| file | line | text |
|---|---|---|
| `brain/src/brain/store/schema.sql` | **58-59** | `speech_outcome TEXT CHECK (speech_outcome IS NULL OR speech_outcome IN` / `('spoken', 'cut', 'cancelled', 'silent')),` |
| `brain/src/brain/store/migrations/0009_speech_outcome.sql` | **68-69** | same |
| `brain/src/brain/store/migrations/0010_source_proposal_run.sql` | **48-49** | same |

All three verified at `1f5c4644`; the commit message's `schema.sql:58-59`,
`0009:68` and `0010:48` are correct (each cites the first line of a two-line
constraint).

A fifth value would therefore be **a migration on a live table**, and it buys
nothing:

* `cut`/`cancelled` already encode the only question the readers ask — *"was
  any of it heard"* — which is `classify`'s own docstring
  (`speech_outcome.py:138-141`): *"The distinction between `cut` and
  `cancelled` is 'was any of it heard', not 'did audio.start fire'."*
* `BROKEN_TERMINALS`' own docstring had already written the answer down
  (`speech_outcome.py:85-91`): *"a reply the engine abandoned is `cancelled`, a
  reply that finished and never needed audio is `silent`."*
* `_write`'s no-audio branch (`:473`) had **always** written `cancelled` for a
  broken terminal. `classify` disagreed with the file it lives in. The two
  agree now.

So a broken terminal joins the cancel class, split by whether any of it was
heard. No migration, no new value.

## 4. The rejected design was DRIVEN, not argued

The obvious fix is to append `"error"` to `CANCEL_MARKERS`. It was not argued
down; it was **run**.

`tests/rules/test_speech_outcome.py:1255-1271`
(`test_the_fact_travels_as_the_terminal_and_not_as_a_word_in_the_reason`):

```python
assert classify("the tts engine reported no error; audio.end",
                audio_started=True, spoken_chars=120, emitted_chars=120,
                terminal="final") == "spoken"
```

With `"error"` in `CANCEL_MARKERS` this returns **`'cut'`** — a reply heard end
to end, recorded as cut short. The substring match fires on a reason string
that merely *contains* the word.

That matters because `why` is written by several independent call sites, each
free text. The writers, verified at `1f5c4644`:

| # | value | where the string is chosen | how it reaches `classify` |
|---|---|---|---|
| 1 | `"audio.start"` | `gateway_voice/session.py:3216` | `_note_audio(True, ...)` → `session.py:1195` → `driven.py:305` |
| 2 | `"audio.end"` | `gateway_voice/session.py:3252` | same |
| 3 | `"tts_cancel"` | `gateway_voice/session.py:3415` (`_cancel_tts`'s default `reason=`) | → `session.py:3476` `_note_audio(False, reason)` |
| 4 | `"barge_in"` | `gateway_voice/session.py:3700` | `_cancel_tts(notify=True, reason="barge_in")` → `:3476` |
| 5 | the floor's `DROP_*` reasons (`why.DROP_QUEUE_REPLACED` `session.py:1990`, `why.DROP_RUN_TERMINAL` `session.py:2165`) | `drop_speech(why_)` `gateway_voice/session.py:2231` | `:2274` `RECORDER.note_cancelled(..., why=why_)` and `:2298` `_cancel_tts(reason=why_)` → `:3476` |
| 6 | `reason=state` — the run's own terminal word | `gateway_voice/session.py:4032` | `_cancel_tts(notify=True, reason=state)` → `:3476`. **This is the path the fault lived on** |
| 7 | `"observer closed"` | `gateway_voice/driven.py:167` | **see §8.2 — in the current tree this reaches `_speech`, the floor hold, not `note_audio`** |

The commit message and the source docstring each list **six** and they are not
the same six — see §8.1. The union is the seven above; six of them reach
`classify` today.

`classify` also asserts the inverse: with no terminal known, the word in the
reason decides nothing (`test_speech_outcome.py:1267-1269`):

```python
assert classify("error", audio_started=True, spoken_chars=120,
                emitted_chars=120) == "spoken", (
    "with no terminal known, the word in the reason decides nothing")
```

## 5. The fix — one constant, one predicate, three readers

`speech_outcome.py:91` keeps the vocabulary in one place:

```python
BROKEN_TERMINALS = ("aborted", "error")
```

and `:94-109` makes it a predicate, `is_broken_terminal(state)`, with **three**
readers where the test had been spelled out three times:

| reader | line | what it decides |
|---|---|---|
| `driven.py` | `:361` | whether to write above the sink loop (task 79's ordering) |
| `_write` | `:473` | `cancelled` against `silent` on the no-audio branch |
| `classify` | `:167` | whether the reply `ended_early` at all — **new** |

`driven.py` no longer spells the tuple: it imports the predicate
(`driven.py:68`), and `test_speech_outcome.py:1283-1284` asserts that
(`assert not hasattr(driven_mod, "BROKEN_TERMINALS")`). This is CLAUDE.md's
`pcm_sec`/`pcm_seconds` rule: a reader and a writer share a fact as one
constant, never as two strings.

`classify` gains a keyword-only `terminal: str = ""`
(`speech_outcome.py:129-130`), and **with the default it is byte-for-byte the
old function** — every existing caller is unaffected. Body, `:167-173`:

```python
broken = is_broken_terminal(terminal)
if not broken and not audio_started and emitted_chars <= 0:
    return "silent"
ended_early = broken or any(marker in (why or "").lower() for marker in CANCEL_MARKERS)
if not ended_early:
    return "spoken"
return "cut" if spoken_chars > 0 else "cancelled"
```

The terminal is carried to the run it belongs to by a new
`RECORDER.note_terminal` (`speech_outcome.py:318-347`, called from
`driven.py:370`). It is **keyed per run** — ruling 1 — never taken from the
observer's `done`, which is the *session's* current run and has moved on while
reply *n* is still draining. It writes nothing, marks nothing and does not
touch `pending`: a terminal is not an outcome, and ruling 2 still belongs to
whoever writes one.

`_write` was also cleaned up as part of this (`:448-456`): `terminal` used to
double as the branch selector, which is why it could only ever reach `classify`
as the word `"error"` inside `why`. A separate `no_audio` flag is the selector
now, and `terminal` means one thing on every path.

## 6. One accident, now a rule

`aborted` was **only ever classified correctly because `"abort"` is a substring
of it**. One of `BROKEN_TERMINALS`' two members worked by coincidence.

That is also why an `aborted`-only test would never have found this. The rule
is now asserted rather than relied on —
`test_speech_outcome.py:1223-1235` parametrises both members against both
`spoken_chars` cases:

```python
@pytest.mark.parametrize("state", ["aborted", "error"])
@pytest.mark.parametrize(("spoken", "expected"), [(0, "cancelled"), (40, "cut")])
```

with the docstring *"`aborted` already worked, by the accident that `"abort"`
is a substring of it; that accident is not the rule, and this asserts the
rule."*

## 7. The live record — zero flips, with the control that had to find rows

Store opened **read-only**
(`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`, `uri=True`),
re-derived for this file at **2026-09-24T04:49Z**. No text column was selected
from any table.

### 7.1 The query

```sql
SELECT COALESCE(t.speech_outcome, 'NULL') AS outcome, COUNT(*) AS n
  FROM turns t
  JOIN runs  r ON r.run_id = t.run_id
 WHERE t.session_id = 'reachy'
   AND t.role       = 'assistant'
   AND r.state      = 'ERROR'
 GROUP BY 1 ORDER BY n DESC;
```

| outcome | n |
|---|---|
| `cancelled` | **15** |
| NULL | **5** |
| `spoken` | **1** |
| **total** | **21** |

**Zero `reachy` assistant turns on an `ERROR` run are recorded `spoken` with no
audio.** No historical row's classification flips under the fix.

### 7.2 The control — a zero is shown a window it must find rows in

The headline is a zero, so the same query is shown over **all** outcomes, and
it returns 21 rows. That is the window: the reader can see the query does find
`ERROR`-run turns, so the zero is a property of the data and not of the filter.

`runs.state` is **UPPER CASE**. The same query with `r.state = 'error'` returns
**0 rows**, against **37** `ERROR` rows in `runs`:

```sql
SELECT state, COUNT(*) FROM runs GROUP BY 1 ORDER BY 2 DESC;
-- PENDING 3848, STREAMING 3693, FINAL 2842, ABORTED 954, ERROR 37, SILENT 15
```

A lower-case filter here is a silent zero. It is recorded because it is the
kind of zero this file's own rule forbids.

### 7.3 The one `spoken` row is genuinely heard

```sql
SELECT t.id, t.ts, t.run_id, t.speech_outcome, t.spoken_ms, t.chunks,
       LENGTH(t.text) AS chars, r.ts AS run_ts,
       (julianday(r.ts) - julianday(t.ts)) * 86400000.0 AS delta_ms
  FROM turns t JOIN runs r ON r.run_id = t.run_id
 WHERE t.session_id='reachy' AND t.role='assistant'
   AND r.state='ERROR' AND t.speech_outcome='spoken';
```

| field | value |
|---|---|
| turn id | 6852 |
| run id | `r31c1ff30af53` |
| `spoken_ms` | **2,040 ms** |
| `chunks` | 1 |
| length of text | **27 characters** (length only; no text selected) |
| turn `ts` | 2026-09-20T07:29:09.476Z |
| `ERROR` transition `ts` | 2026-09-20T07:29:09.**477**Z |
| delta | **+1.0 ms — the transition is stamped AFTER the turn row** |

2,040 ms of audio against 27 characters is a reply that was spoken. Its `ERROR`
transition lands 1 ms *after* the turn row, so `audio.end` had already written
the column: this row would not flip.

### 7.4 Why the zero, and what it does not mean

The zero is because the live path has so far been the **masked** arm (§2):
`note_run_end` wrote first and `classify` never decided these rows. The
**unmasked** arm has simply not been hit in this table yet. The zero is
evidence that the fix rewrites no history — it is **not** evidence that the
hole was not reachable.

### 7.5 `reachy-iv` — counted separately, never pooled

`reachy-iv` holds the other `ERROR` runs (**16** distinct run ids to `reachy`'s
21, 37 together). All **16** of its assistant turns on `ERROR` runs have
`speech_outcome` NULL — it has no voice gateway, so nothing ever writes the
column. Pooling it with `reachy` would dilute the denominator with rows that
cannot carry an outcome at all.

## 8. Faults found while writing this record

These carry the same weight as the findings. Three are in task 81's own
artefacts.

### 8.1 Task 81's commit message and its own docstring list different `why` writers

The commit message (`a107e6d3`) says the six are
`"audio.start"`, `"audio.end"`, `"tts_cancel"`, `"barge_in"`, **`reason=state`**,
`"observer closed"`.

`speech_outcome.py:152-154` and `test_speech_outcome.py:1160-1161` say the six
are `audio.start`, `audio.end`, `tts_cancel`, `barge_in`, **the floor's
`DROP_*` reasons**, `"observer closed"`.

Both lists are called "six call sites" and neither is the other. The union is
**seven** (§4). The source's list is the one in the tree, so it wins; but the
member it drops — `reason=state`, `session.py:4032` — is **the very path the
fault lived on**, which is the one that should not have been dropped from a
list justifying this fix. Recorded, not edited.

### 8.2 `"observer closed"` does not reach `classify` in the current tree

`driven.py:167` is `self._speech(False, "observer closed")`. `_speech`
(`driven.py:250`) is the **floor hold** callback; it does not call
`note_audio`. The only two callers of `RECORDER.note_audio` are
`driven.py:305` and `session.py:1195`, and neither is reachable from `aclose`
with that string.

So `speech_outcome.py:78-82` — *"`aclose` passes 'observer closed'"* — is true
of the hold, not of the outcome path, and `"observer closed"` is a **latent**
`why` writer rather than a live one. It is still exercised as a `why` in
`classify`'s own table (`test_speech_outcome.py:118-119`), and `"closed"` is a
live member of `CANCEL_MARKERS`, so the substring argument of §4 does not
depend on it. Recorded because a reader counting writers from the docstring
will count one that no longer writes.

### 8.3 Task 81's test file cites PRE-fix line numbers for `driven.py`

`test_speech_outcome.py:1168` and `:1170` say *"`driven.py:391` calls
`note_run_end` before the sinks"* and *"neither `driven.py:391` nor `:433`
fires"*.

Those are the line numbers **before** the fix. At `a107e6d3^` the two
`note_run_end` calls were at `:391` and `:433`; the commit added 20 lines to
`driven.py` above them, moving them to **`:403`** and **`:445`**. The comment
was written against the file it was replacing. The commit *message* has the
post-fix numbers and is right.

### 8.4 `is_broken_terminal`'s docstring cites a comment line

`speech_outcome.py:104` says the substring test is *"what `driven.py:358` has
always done"*. `driven.py:358` is a **comment line** at `1f5c4644`; the call is
`driven.py:361`. Off by three, in the same commit that introduced it.

### 8.5 `:444` is the guard, `:445` is the call

The commit message cites *"(`:383`/`:403` and `:444`)"*. `:383` and `:444` are
the two `if not self.audio_open` guards; the calls are `:403` and **`:445`**.
The first pair is written guard/call and the second is written guard only. Not
wrong, but asymmetric enough to mislead a reader diffing the two arms. §2's
table gives both.

### 8.6 Two live counts have moved since the commit

Re-derived at 04:49Z, against the commit's stamps:

| figure | commit `a107e6d3` | re-derived 2026-09-24T04:49Z |
|---|---|---|
| `reachy` ERROR-run turns by outcome | cancelled 15, NULL 5, spoken 1 (21) | **unchanged** |
| the one `spoken` row | 2,040 ms, 27 chars, +1 ms | **unchanged** |
| `runs` rows with `state='ERROR'` (the lower-case control's denominator) | 36 | **37** |
| `reachy-iv` ERROR-run turns | 15, all NULL | **16, all NULL** |

The two that moved are both the *control's* denominators, not the headline.
One new `ERROR` run has landed on each session since the commit. The headline
zero and its 21-row window are unchanged.

### 8.7 The receipt number in the brief for this file was not `a107e6d3`'s

The brief for this record said task 81 rode *"a green 5972 receipt taken at
`a107e6d3`"*. `a107e6d3`'s own message records **5,967 passed, 12 skipped, 13
deselected, 1 xfailed — 5,957 + 10, reconciled**. The suite was **not** re-run
for this file (this task is a write of the record only), so 5,967 is recorded
as the commit's own receipt and 5,972 is recorded as not being this commit's
number.

## 9. The tests — ten new cases, each seen to fail first

`tests/rules/test_speech_outcome.py:1146-1288`, under the banner
*"TASK 81 — a broken terminal is classified by whether any of it was heard"*.

The shared driver is `_audio_then_terminal` (`:1175-1203`), which spells the
live shape: `user_message_ack`, `attach`, `assistant_delta`,
`note_audio(True, "audio.start")`, then the `run_state` frame through the
**production** `RunObserver.on_frame`, then the socket's own
`note_audio(False, state)`. It asserts `observer.audio_open` before the
terminal and asserts the column is still NULL after it, so the test cannot
quietly become a test of the masked arm.

| test | line | cases |
|---|---|---|
| `test_an_error_ended_reply_that_made_no_sound_is_cancelled` | 1207 | 1 — **the fault** |
| `test_an_error_ended_reply_partly_heard_is_cut` | 1216 | 1 |
| `test_both_broken_terminals_are_read_the_same_way` | 1226 | 4 (`aborted`/`error` × `spoken` 0/40) |
| `test_a_reply_that_ended_normally_and_was_heard_is_still_spoken` | 1239 | 1 — **regression guard** |
| `test_a_reply_that_never_had_audio_at_all_is_still_silent` | 1246 | 1 — regression guard, other outcome |
| `test_the_fact_travels_as_the_terminal_and_not_as_a_word_in_the_reason` | 1255 | 1 — §4's rejected design |
| `test_the_broken_terminal_predicate_is_the_one_the_gateway_reads` | 1274 | 1 — one constant, three readers |
| | | **10** |

The one the ruling asked for — an error-ended reply that made no sound, driven
through the production `RunObserver.on_frame` — failed pre-fix with:

```
AssertionError: assert 'spoken' == 'cancelled'
```

which is **task 79's failure text to the character**.

**The orchestrator re-ran this independently**, with both source files reverted
to HEAD: **7 failed, 3 passed**. The 3 that pass on both sides are the
regression guard and the two `aborted` cases — they must, because `aborted`
already worked by the accident of §6. Files restored and sha-verified
afterwards.

*Recorded, not measured here*: the 7/3 split and the pre-fix failure text are
the orchestrator's readings at the stamps it took them; this file did not
re-run the suite.

## 10. Task 79's ordering was left in place deliberately — said, not acted on

For the **outcome value alone**, task 79's above-the-loop broken-terminal write
(`driven.py:392-403`) is now redundant: `classify` reaches the same answer from
the terminal, and the new tests prove it. It was **not** removed. Two reasons,
both recorded and neither acted on:

1. A broken-terminal reply with **no sink attached** would get no write at all
   unless the guard below the loop (`driven.py:444`) changed too — `broken` is
   excluded there precisely because `:403` is expected to have handled it.
2. The **ledger stamp's writer** would change. `_stamp`
   (`speech_outcome.py:497`) records every write to the column with its
   `why`/`terminal`; moving the write moves which path is on the row, and
   results 75 B.2's rows are read as provenance.

Removing it is a separate change with its own evidence. It was said here and
not done.

## 11. Context, not task 81's — the two residual windows

Results 79 §6.2 and §6.3 record two windows that this task did **not** touch
and does **not** close. They belong to task 79's fault, not to 81's, and are
listed here only so a reader of this file does not go looking for them:

* **§6.2** — a reply **queued behind the floor** holds a whole reply's worth of
  text where `_speech_pending` cannot see it, so the predicate reads "no speech
  pending" and the terminal writes `'silent'`.
* **§6.3** — a **driven socket not yet attached** at the terminal is
  indistinguishable from one that never will attach (the `?speak=0` harness
  socket); `'silent'` is written and the later `audio.end` corrects it.

Neither is affected by task 81, in either direction.

## 12. Deploy

* **Commit**: `a107e6d3`, *"task 81: a broken terminal is a fact classify reads,
  not a word in the reason"*, 2026-09-24T01:17:22Z. Three files
  (`git diff --numstat a107e6d3^ a107e6d3`): `driven.py` **+16/−4** — the
  import, the predicate call and the `note_terminal` call;
  `speech_outcome.py` **+104/−12**; `test_speech_outcome.py` **+147/−0**.
* **Live since** the **2026-09-24T04:35:19Z** restart, on commit `6f9c9b34`
  (*"task 83 B: the PCM send-ahead is bounded at 2 s"*). Task 81 did not get a
  restart of its own — it **rode task 83 B's**.
* **Re-read for this file**: the running brain is pid **3753475**, the child of
  the `uv run brain` wrapper pid **3753416**.

  ```
  $ ps -o pid=,ppid=,lstart= -p 3753475 3753416
  3753416    2131 Thu Sep 24 04:35:21 2026
  3753475 3753416 Thu Sep 24 04:35:22 2026
  ```

  Two and three seconds after the recorded restart stamp, which is the unit's
  own start — the same two-second shape results 79 §7.5 recorded. This box is
  UTC (`date -u` read 04:49:21Z in the same window).
* **HEAD is now `1f5c4644`**, one docs-only commit later.
  `git diff 6f9c9b34..HEAD -- brain/ body/` is **empty**, so the code running on
  pid 3753475 is still task 81's.

## 13. Provenance

* **Box**: gx10-1, DGX Spark, Ubuntu 24.04 arm64. Every reading in this file is
  this box's.
* **Code**: `a107e6d3` for the change. All source line numbers cited here were
  opened and verified at `1f5c4644`, where `driven.py`, `speech_outcome.py`,
  `session.py`, `schema.sql` and the two migrations are unchanged from
  `a107e6d3`.
* **Data**: the live store, opened **read-only**
  (`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`, `uri=True`),
  nothing copied off it, read at **2026-09-24T04:49Z**. Queries are printed in
  full in §7; no temporary artefact under `bench/` was produced for this file.
* **Recorded, not measured here**: §9's 7/3 pre-fix split, §9's failure text
  and §8.7's 5,967-test receipt are the orchestrator's and the committing
  session's readings at the stamps they name. §12's pid and start times were
  re-read for this file.
* **Not carried here**: the working session's own reasoning about why
  `note_terminal` is keyed per run rather than on the observer — it is in
  `speech_outcome.py:320-338` and is not re-derived in this file.
* **Nothing was changed to write this file.** No code, no knob, no restart, no
  commit, no push. One new file.
* **No reply text, no clause text and no turn text appears anywhere in this
  file.** §7 is built from run ids, turn ids, timestamps, durations, a
  `LENGTH()` and counts only. `turn_cut.partial` and `tts_trace` were never
  queried.
