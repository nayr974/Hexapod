# Results 79: a reply being spoken is no longer recorded `silent`

Box: **gx10-1** (DGX Spark, Ubuntu 24.04 arm64). Raw under `bench/79/gx10-1/`.
Code at `74eabaf0`; HEAD `766e1491`, working tree clean. Written **2026-09-24
00:0xZ** (`date -u`, this box), recording work done 2026-09-23.

All source line numbers below were opened and checked at `766e1491` before
being written here. The three that were wrong somewhere upstream are named in
§4.5 and §7.4 rather than silently fixed.

---

**What this file establishes.** `turns.speech_outcome` said `'silent'` about
replies the robot was speaking out loud. Not rarely: on the live session
**254 of 1,760 driven replies (14.4 %)** over sixteen days, for a median
**2.36 s** and once for **20.3 s** each, **763.2 s of column-time** in total.
The cause is one predicate that cannot answer the question it was asked —
`audio_open` cannot tell *"no audio"* from *"audio **not yet**"*, and on the
driven path "not yet" is the normal case, because the reply's first PCM
arrives **0.41 to 0.59 s after** the run's terminal frame (task 75 Part A).
It is a predicate fault, not a race: nothing is mistimed, the wrong question
is being asked.

The fix asks the sockets instead, through a three-valued predicate that
**fails to NULL and never to `silent`**. Two ordering facts decide where the
write goes, and both were **seen** — each as a test that failed — rather than
reasoned.

**Three things in here are faults, and they carry the same weight as the
fix.** One is live and **deliberately left in the tree** for a ruling:
`speech_outcome.classify` calls an `error`-ended reply `'spoken'` (§6.1).
Two are residual windows of this same fault that this task did **not** close
(§6.2, §6.3). And §4.5 records four faults in **this task's own
instruments** — including a published bench figure that is wrong, and a rate
table whose denominator is not the denominator the headline uses.

---

## 1. The fault — `audio_open` could not answer the question

Before `74eabaf0`, `driven.py:366` read:

```python
if not self.audio_open:
    ...
    self._speech(False, f"terminal {self.done}")
    RECORDER.note_run_end(self, self.done, run_id=str(run_id))
```

`audio_open` is the **session's** flag (`driven.py:296`, set at the speaking
socket's `audio.start` and cleared at its `audio.end`). At a run's terminal it
was False exactly when no audio was flowing **on that session at that
instant**. For a driven reply that is not "this reply made no sound"; it is
"this reply has not made a sound **yet**".

What `note_run_end` then writes is not ambiguous. `_write`'s terminal branch
(`brain/src/brain/mind_loop/speech_outcome.py:377-382`):

```python
elif terminal:
    outcome = ("cancelled" if any(b in terminal.lower() for b in BROKEN_TERMINALS)
               else "silent")
```

So a `final` terminal on a reply whose PCM was still half a second away wrote
`'silent'`. It was overwritten by `audio.end` 0.7 to 9.7 s later — because
`audio.start` clears the recorder's `marked` flag (`speech_outcome.py:194`),
so the later write lands — **and was never overwritten at all when the audio
was cut off first**. Every one of the 256 rows in `lied.csv` for the live
session carries `terminal_state = FINAL`, which is the expected shape: a
broken terminal writes `'cancelled'`, never `'silent'`.

```
$ python3 -c "import csv,collections; print(collections.Counter(
    r['terminal_state'] for r in csv.DictReader(open('bench/79/gx10-1/lied.csv'))
    if r['session']=='reachy'))"
Counter({'FINAL': 256})
```

The damage is not the final value of the column — it is the **interval**. For
a median 2.36 s, and once for 20.3 s, any reader that looked read `'silent'`
about a reply that was audible in the room: task 18's digest, the corpus, task
75's `SpeechProbe`.

## 2. The fix — one predicate, asked not re-spelled, three-valued

`driven.py:432`:

```python
if not self.audio_open and not broken and self._pending_speech() is False:
    RECORDER.note_run_end(self, self.done, run_id=str(run_id))
```

`RunObserver._pending_speech` (`driven.py:435`) asks every attached sink for
`VoiceSession._speech_pending` (`session.py:2952`) — the predicate
`_maybe_finish_turn` itself turns on, which reads four attributes and no more:

```python
return (
    self._current is not None
    or any(not task.done() for task in self._producing)
    or not self._queue.empty()
    or self._audio_pending()
)
```

It is **asked, not re-spelled**. Spelling the same question a second time in
`driven.py` is the two-readings fault CLAUDE.md names — task 34's `pcm_sec`
against `pcm_seconds` — where one copy is updated and the other passes for
ever. The call takes no lock and awaits nothing, so it is safe from a frame
handler.

**It returns True / False / `None` = *could not be asked*, and the call site
tests `is False`.** An unreadable predicate therefore writes **nothing**, and
the turn stays NULL. NULL already means "reached the gateway, outcome not yet
known", which is the truth in that case.

**The fail-to-NULL asymmetry is deliberate and is the opposite default from
task 75 Part B's `speaking_verdict`,** where a missing row reads *not busy*.
There a missing row costs one gist call. Here it costs the truth about a
reply, and it costs it **permanently**: a `'silent'` written over a reply
whose `audio.end` never arrives is never corrected by anything.

**With no sink attached the answer is False, not unknown.** Only
`attach_driven` (`session.py:1883`, via `self._observer.attach(self)` at
`session.py:2010`) ever attaches a sink — grep confirms it is the only call
site — so a session with none is a session on which nothing could ever speak
the reply. `'silent'` is the true word there, and **task 20 Part A still
holds**. A sink that *is* attached and cannot answer is the other case, and it
is `None`.

**Every sink is asked, not only this run's.** Reply *n*'s socket is still
draining when run *n+1* is acked (`driven.py:511`), and its
`_speech_pending` is True while it drains. That reads as "speech is pending on
this session", so *n+1*'s terminal writes nothing and its turn stays NULL
until its own audio ends — which is right, because *n+1*'s outcome is not
known yet.

## 3. The two ordering facts — both seen, neither reasoned

These are the interesting part of the task. Where the write goes is not
deducible from the fix; it was found twice by moving the call and watching a
test fail.

### 3.1 The write moved BELOW the sink loop

`on_run_end` is where a driven socket flushes its cutter: `session.py:2118`
→ `session.py:2141` → `_on_terminal` (`session.py:3923`), whose first act
after the tag carry is `for clause in self._cutter.flush(EMIT_END_OF_STREAM)`.

So a reply **under the live 37-character first-cut floor** has **not one
character anywhere in the pipeline** when the terminal frame arrives —
`_speech_pending()` is legitimately False — and has a clause in flight
immediately after the loop has run. Asked above the loop, the new predicate
answers "nothing pending" on **exactly the replies that are about to speak**:
the old guard's fault wearing a new predicate.

The floor is 37 characters, not 120: `BRAIN_FIRST_CLAUSE_MIN_S=2.0` converts
at `brain/src/brain/turn/pacing.py:545` (`first_clause_min_chars`, results
29's affine fit inverted at its p5 lower bound — `(2000 − (697.80 − 913.9)) /
60.146 = 36.85`, rounded up) and is `max()`-ed against the session knob in
`PacingConfig.first_cut_min_chars` (`pacing.py:593`), reached from
`session.py:1236`. The `BRAIN_VOICE_TTS_FIRST_CUT_CHARS=120` in §7.5's step
line is a **different knob** — the first cut's character *ceiling*
(`config.py:212`), not its floor.

Proven by moving it. With the call above the sink loop:

```
FAILED test_a_short_reply_cut_only_at_the_terminal_is_not_recorded_silent
AssertionError: a reply flushed by its own terminal was recorded 'silent'
before it had made a sound
```

### 3.2 A BROKEN terminal keeps the write where it was

`aborted` / `error` are read from the recorder's own constant
(`speech_outcome.py:91`, `BROKEN_TERMINALS = ("aborted", "error")`), imported
at `driven.py:68` and tested at `driven.py:358`, so the two files cannot drift
on which words mean broken.

For those the write stays **before** the sinks (`driven.py:380-391`). Deferred
with the rest, the socket's own path runs `_cancel_tts(notify=True,
reason=state)` (`session.py:3937`) and reaches `classify`, whose
`CANCEL_MARKERS = ("cancel", "abort", "barge", "closed", "interrupt")`
(`speech_outcome.py:83`) contain **no `"error"`** — so `ended_early` is False
and a reply that made no sound at all came out `'spoken'`. Caught by the
`[error]` parameter of the broken-terminal test:

```
FAILED test_a_broken_terminal_is_still_cancelled[error]
AssertionError: assert 'spoken' == 'cancelled'
```

`[aborted]` passed throughout — `"abort"` *is* a cancel marker. One parameter
of one test is the whole difference, and it is why the case is parametrized.

---

## 4. The count — two provenances, labelled, never blended

Read at **2026-09-23T23:37:32Z** (`date -u`, this box). The live store was
opened read-only (`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`,
`uri=True`) and nothing was copied off it.

The queries **are** the scripts: `bench/79/gx10-1/count.py` (both provenances,
one pass, output `count.json`), `bench/79/gx10-1/by_day.py` (the same reader
split by the day of the run's terminal, output `by_day.txt`), and
`bench/79/gx10-1/lied.csv`, the unfiltered per-row table. Every number in this
section names which of the three produced it.

### 4.1 EXACT — the `speech_outcome_set` stamp rows (task 75 B.2)

Source: `count.py`'s first query, `count.json` → `exact`.

```sql
SELECT ts,
       json_extract(json,'$.turn_id')  AS turn_id,
       json_extract(json,'$.run_id')   AS run_id,
       json_extract(json,'$.outcome')  AS outcome,
       json_extract(json,'$.why')      AS why,
       json_extract(json,'$.terminal') AS terminal
  FROM ledger
 WHERE source='gateway'
   AND json_extract(json,'$.event')='speech_outcome_set'
 ORDER BY id
```

| | |
|---|---|
| stamp rows | **6** |
| window | 2026-09-23T22:52:41.475Z .. 22:56:44.538Z |
| replies stamped | 6 |
| writes from the terminal arm (`terminal` non-null) | **0** |
| `silent`-then-corrected pairs | **0** |

**The zero is shown a window it must find rows in.** A reader that returns
zero is not believed until it is. The same six replies were put back through
the reconstruction (`count.json` → `exact.cross_check`): every one of them had
its first PCM **3.40 to 28.41 s BEFORE** its terminal, so `audio_open` was
True when the terminal landed and **no terminal write was owed on any of
them**. The zero is the stamps agreeing with the traces, not a reader that
cannot see.

| run | terminal → first PCM | trace reason |
|---|---|---|
| `r824d6f37440b` | −6.186 s | barge |
| `r34f1660061de` | −3.397 s | audio_end |
| `r50a76fe733bb` | −3.900 s | audio_end |
| `r997e56649d8d` | −5.613 s | audio_end |
| `r9acd4d2ac49e` | −28.412 s | barge |
| `r8e13150fb8d2` | −21.686 s | audio_end |

**This provenance does not reach back.** The stamps begin at the restart that
carried task 75 Part B — 45 minutes before the read. It can say nothing about
history, and it is not asked to.

### 4.2 RECONSTRUCTED — `runs` terminal against the reply's own `tts_trace`

`store.set_speech_outcome` is a bare UPDATE and `turns` has no `updated_at`,
so the column itself cannot say when or how often it was written. History has
to come from the traces. Terminal = `MIN(ts)` per `run_id` per terminal state
group, because `runs` holds one row per state **transition**:

```sql
SELECT run_id, state, min(ts) AS ts FROM runs
 WHERE state IN ('FINAL','ABORTED','ERROR','SILENT')
 GROUP BY run_id
```

First PCM = `tts_trace.t0_ts` + `totals.t_first_chunk_ms`; last sent frame =
`t0_ts` + `totals.t_last_sent_ms`.

**Populations are split by `session_id` before anything is counted.** Live
session `reachy` only below; the bench sessions are counted separately in
§4.3 and are **never pooled** with it (CLAUDE.md's grouping rule, and the
night the `bench-56` sessions were pooled into a "50-run").

**The qualifier is in the data, not in the prose.** `audio_open` is the
session's flag and is single-valued, so a terminal that fell inside **another**
reply's audio found it True and the old code wrote **nothing at all**. Those
are the NULLs the old code left, not lies, and `count.py` excludes them by
computing each session's audible spans from the traces themselves. **2** live
replies are excluded that way.

| live session `reachy` | |
|---|---|
| driven replies with a trace and a terminal | **1,760** |
| terminal before the reply's own first PCM | **254 (14.4 %)** |
| first PCM after the terminal: min / p50 / max | 0.171 / **0.567** / 6.508 s |
| `'silent'` held: min / p50 / p95 / max | 0.213 / **2.359** / 6.726 / **20.349 s** |
| total time the column lied | **763.2 s** |
| what they turned out to be | 204 `spoken`, 35 `cancelled`, 12 `cut`, 3 NULL |
| excluded — terminal inside another reply's audio | 2 |
| window | 2026-09-07T10:19:44.810Z .. 2026-09-23T22:55:50.669Z |

**45 of the 254 had a trace reason other than `audio_end`** (`count.json` →
`ended_by_cancel_not_audio_end`) — the reply's audio was cut off, so the
correction that landed was a cancel's and not `audio.end`'s, and the reply
ended `cut` or `cancelled`. The outcome column's 35 + 12 = 47 is not the same
45: two replies whose trace reason **was** `audio_end` nonetheless ended
`cut`. The 45 is a fact about the trace's reason field; the 47 is a fact about
the turn.

```
$ python3 -c "import csv,collections; rows=[r for r in csv.DictReader(
    open('bench/79/gx10-1/lied.csv')) if r['session']=='reachy']; print(
    collections.Counter((r['trace_reason']!='audio_end', r['outcome']) for r in rows))"
Counter({(False,'spoken'):206, (True,'cancelled'):35, (True,'cut'):10,
         (False,''):3, (False,'cut'):2})
```

(206 and not 204 because `lied.csv` is the **unfiltered** table — see §4.5.1.)

### 4.3 The rate is not one rate

One rate over sixteen days is two populations read as one. Split by the day of
the run's terminal (`by_day.py` → `by_day.txt`, live session only):

| day | driven | lied | share | held p50 | held max |
|---|---|---|---|---|---|
| 2026-09-07 | 200 | 11 | 0.055 | 2.002 | 2.974 |
| 2026-09-08 | 9 | 0 | 0.000 | — | — |
| 2026-09-10 | 18 | 0 | 0.000 | — | — |
| 2026-09-11 | 239 | 23 | 0.096 | 2.194 | 5.688 |
| 2026-09-12 | 159 | 12 | 0.075 | 2.816 | 4.626 |
| 2026-09-13 | 106 | 30 | 0.283 | 2.335 | **20.349** |
| 2026-09-14 | 124 | 32 | 0.258 | 2.274 | 10.000 |
| 2026-09-15 | 132 | 19 | 0.144 | 2.277 | 7.068 |
| 2026-09-16 | 140 | 48 | 0.343 | 2.378 | 8.020 |
| 2026-09-17 | 50 | 19 | **0.380** | 2.186 | 13.192 |
| 2026-09-18 | 58 | 14 | 0.241 | 2.092 | 13.561 |
| 2026-09-19 | 128 | 20 | 0.156 | 3.346 | 18.421 |
| 2026-09-20 | 31 | 8 | 0.258 | 3.443 | 5.905 |
| 2026-09-21 | 68 | 13 | 0.191 | 3.188 | 5.649 |
| 2026-09-22 | 37 | 4 | 0.108 | 1.963 | 5.026 |
| 2026-09-23 | 69 | 3 | **0.043** | 3.217 | 4.456 |

**Read this table with §4.5.2 open**: its columns are not the headline's
columns. It sums to 1,568 driven and 256 lied, against §4.2's 1,760 and 254.

**Today's three**, and they are task 75 Part A's measurement arriving a second
time from a different instrument:

| run | terminal → first PCM | `'silent'` held | outcome |
|---|---|---|---|
| `r75b56f65f181` | +0.519 s | 3.217 s | spoken |
| `rcd616dccf825` | +0.521 s | 3.175 s | spoken |
| `re782f8d5dfe3` | +0.520 s | 4.456 s | spoken |

All three land inside task 75 Part A's independently measured **0.41 to
0.59 s** over its eight calls, and each read `'silent'` for **3.2 to 4.5 s**
while it was being said out loud.

### 4.4 Bench sessions, separately

`count.json` → `reconstructed.bench`. These are harness sessions
(`bench19-speak`, `t21b8`, `t21b2`), pooled with each other and with nothing
else:

| bench sessions | |
|---|---|
| driven replies with a trace and a terminal | 46 |
| terminal before first PCM | **10 (21.7 %)** |
| first PCM after the terminal: min / p50 / max | 0.594 / 2.121 / 45.923 s |
| `'silent'` held: min / p50 / p95 / max | 1.048 / 4.466 / 63.202 / 72.716 s |
| total | 213.9 s |
| what they turned out to be | 5 `spoken`, 3 `cut`, 2 `cancelled` |
| excluded — terminal inside another reply's audio | 5 |
| window | 2026-09-07T15:02:50.166Z .. 2026-09-12T04:13:58.045Z |

**These are not the figures `bench/79/gx10-1/NOTES.md` and `74eabaf0`'s commit
message carry** (both say 15 lied, 32.6 %, p50 18.152 s, max 123.139 s). Those
are wrong; see §4.5.1. The table above is `count.json`'s, which applies the
exclusion the file's own predicate requires.

### 4.5 Faults in this task's own instruments

Four, found while checking the brief's figures against the committed
artifacts. Three are recorded here and **not** fixed in the artifacts, because
`bench/79/` is committed and out of this file's scope; the fourth is a line
number already corrected.

#### 4.5.1 The published bench figures are the unfiltered table — WRONG

`NOTES.md`'s bench column, and the same figures in `74eabaf0`'s commit
message, were computed over **all 15** bench rows of `lied.csv` rather than
over the 10 that survive the exclusion the surrounding prose itself states.
`lied.csv` is documented as unfiltered (271 rows = 254 live lies + 15 bench
rows + 2 masked live replies), so the bench column silently counted the **5**
masked bench replies as lies.

```
$ python3 - <<'EOF'
import csv, statistics
rows=[r for r in csv.DictReader(open('bench/79/gx10-1/lied.csv'))
      if r['session']!='reachy']
held=[float(r['silent_held_s']) for r in rows]
print(len(rows), round(statistics.median(held),3), max(held), round(sum(held),1))
EOF
15 18.152 123.139 504.5
```

Exactly `NOTES.md`'s bench numbers. The correct ones are `count.json`'s:
**10 of 46 (21.7 %)**, p50 4.466 s, max 72.716 s, 213.9 s total. The live
column of the same table is **not** affected — it reproduces `count.json`
exactly — so the headline 254 / 14.4 % / 763.2 s stands. The fault is one
column of one table, computed from the wrong file.

This is the same shape as the fault §4.6 records about the orchestrator's
first query: a population filtered in the prose and not in the code.

#### 4.5.2 `by_day.py`'s denominator is not `count.py`'s

`by_day.py` has **no** `audio_open_at_terminal_from_another_reply` check and
`continue`s on `if first_ms is None`. So its numerator includes the 2 masked
live replies and its denominator **drops every reply that made no sound at
all**:

```
$ awk 'NR>1{d+=$2; l+=$3} END{print d, l}' bench/79/gx10-1/by_day.txt
1568 256
```

against §4.2's 1,760 and 254. Every daily share in §4.3 is therefore computed
on a smaller denominator and a slightly larger numerator than the headline
rate, and **the two are not directly comparable**. The table's *shape* — a
rate that moves by a factor of nine across the fortnight — is unaffected, and
that shape is all §4.3 is used for. The individual shares are not republished
anywhere as the rate.

#### 4.5.3 Thirteen replies are unreconciled between the two readers

§4.6's re-derivation reaches a denominator of **1,747** where `count.py`
reaches **1,760**. The 185 no-sound replies explain the gap between 1,562 and
1,747, and `by_day.py`'s 1,568 implies **192** live replies with no
`t_first_chunk_ms`, not 185. **13 replies differ between the two readers and
the difference is not explained by anything in the record.** `74eabaf0`'s
commit message names the 13; the handoff brief's wording ("1,562 against
1,760, because ... 185") implies the 185 closes it, and it does not. It is
recorded here as open, and it does not move the rate: 252/1,747 and 254/1,760
are both 14.4 %.

> **UPDATE 2026-09-24 (protocol audit): the 13 is LOCATED, and it is not a
> disagreement between two valid readings.** A third reader, writing from the
> schema and cutting at §4.2's own window end, reproduces **1,760** exactly and
> splits it **1,568 with a `t_first_chunk_ms` + 192 without = 1,760**. §4.6's
> 1,562 and 185 sum to 1,747, and 1,568 − 1,562 = **6** while 192 − 185 =
> **7**; 6 + 7 = **13**. So the whole residual sits in §4.6's own two figures,
> and because §4.6's queries were never carried it cannot be traced further
> than that. **It still does not move the rate**, and the item stays open —
> now as *"a second reader's two uncarried numbers, unreproducible"* rather
> than *"two readers disagree"*. §9.2 has the query.

#### 4.5.4 A line citation corrected before the commit

`_speech_pending` was cited as `session.py:1209` in the working notes. It is
at **`session.py:2952`**, verified by opening the file at `766e1491`. The
commit message carries the corrected number.

### 4.6 The orchestrator's independent re-derivation

Before committing, the count was re-derived by a second reader writing its
query **from the schema** rather than from `count.py`, using `t0_ts` +
`totals.t_first_chunk_ms` as first PCM. It found **252** lies with a gap
distribution **identical to the first reader's**: min 0.171 / p50 0.567 /
max 6.508 s.

> **MARKED 2026-09-24 (protocol audit): the numbers in this section are
> DERIVED, not carried.** 252, 1,747, 1,562, 185 and the min/p50/max above have
> **no query in this file and no script in `bench/79/`** — the paragraph above
> says so, and this line says what follows from it: they may be cited as a
> second reader's agreement and may **not** be cited as a measurement anyone
> can rebuild. §9.2 re-derives what a third reader finds, with its query, and
> the residual 13 of §4.5.3 turns out to live **entirely inside these five
> numbers**.

> The literal text of those queries was not carried into this file; what
> follows is the shape as the handoff describes it, marked as such rather
> than presented as a transcript. The reproducible readers are `count.py`
> and `by_day.py`.

Three things are worth more than the agreement:

* **The first attempt returned ZERO.** It filtered `runs.state` in lower case
  (`state IN ('final','aborted',...)`) when the column is **UPPER**
  (`PENDING`, `STREAMING`, `FINAL`, `ABORTED`, `ERROR`, `SILENT`). That is
  CLAUDE.md's *filter that silently does not filter* — it returned a clean,
  plausible, empty answer — and it was caught **only** because the reader
  carried a control that had to find rows. A zero shown no such window would
  have been published.
* **The denominators differed, and the smaller one was wrong.** Requiring the
  trace to carry `totals.t_first_chunk_ms` **dropped the 185 replies that
  made no sound at all**. Those are true negatives: a reply that made no sound
  is exactly what `'silent'` is for, and it belongs in the denominator of
  "how often was the column wrong". Put back: **252/1,747 = 14.4 %**, the
  first reader's figure to the decimal. (The residual 13 is §4.5.3.)
* **The lie counts differ by 2** — precisely the two replies whose terminal
  fell inside another reply's audio, which one reader excludes and the other
  never modelled. The exclusion is right and the agreement is therefore 252 +
  2 = 254.

That the two readers agree on the **gap distribution to three decimals** is
the stronger result: the two excluded replies do not move min, p50 or max at
all, which is what a two-row difference in a 254-row population should look
like.

### 4.7 Ledger traps observed

They cost time; they belong in the record so they cost it once.

* **`ledger.ts` is a COLUMN, not a key.** `json_extract(json,'$.ts')` is NULL
  on `tts_trace` rows. The trace's own clock is `t0_ts` **inside** the json;
  the row's arrival time is the column.
* **`tts_trace` rows are NOT double-encoded.** `model_gateway`'s 28,041 rows
  are; a reader that applies `json.loads` twice by habit gets a `str` back
  here and fails in a way that looks like missing data.
  **(Correction, 2026-09-24: 28,041 is not a constant. The same count
  read 29,514 on 2026-09-24 and rises while that source writes. And
  `json_type(json_extract(json,'$'))` is not the control for this shape
  -- it unwraps the string first and answers `object` either way; the
  control is `json_type(json)` directly, `text` on a double-encoded row
  and `object` on a sound one.)**
* **`runs` holds one row per state TRANSITION.** A terminal is `MIN(ts)` per
  `run_id` per state group, never `SELECT ... WHERE state='FINAL'` alone.
* **History had to come from traces at all** because `set_speech_outcome` is a
  bare UPDATE and `turns` has no `updated_at`. The column cannot say when or
  how often it was written; only the stamp rows of §4.1 can, and they begin
  45 minutes before the read.

---

## 5. The tests

Seven new cases in `tests/rules/test_speech_outcome.py` (**+222 lines**, five
functions, two of them parametrized), on the file's existing `driven_socket` /
`bind_recorder` / `drain` harness, so the run binding under test is the real
`RunObserver` and the real `VoiceSession`.

| line | case | side |
|---|---|---|
| 939 | `test_a_reply_still_being_spoken_is_not_recorded_silent` | new behaviour |
| 985 | `test_a_terminal_with_no_speaker_attached_is_still_silent` | regression guard |
| 1009 | `test_a_broken_terminal_is_still_cancelled[aborted]` | regression guard |
| 1009 | `test_a_broken_terminal_is_still_cancelled[error]` | regression guard |
| 1042 | `test_an_unreadable_pending_read_writes_nothing[raises]` | new behaviour |
| 1042 | `test_an_unreadable_pending_read_writes_nothing[missing]` | new behaviour |
| 1091 | `test_a_short_reply_cut_only_at_the_terminal_is_not_recorded_silent` | new behaviour |

**Each was seen to fail first**, and the four that test new behaviour were
**re-run independently by the orchestrator** against `driven.py` reverted to
`HEAD` — the file saved and restored by sha256
`6c97fae2923adeebad09b9c15a83eb13628e7cd72cb5b8b78be880af809f2331`, verified
identical afterwards:

```
FAILED test_a_reply_still_being_spoken_is_not_recorded_silent
FAILED test_an_unreadable_pending_read_writes_nothing[raises]
FAILED test_an_unreadable_pending_read_writes_nothing[missing]
FAILED test_a_short_reply_cut_only_at_the_terminal_is_not_recorded_silent
4 failed, 4 passed, 37 deselected in 0.62s
```

The other three are regression guards that must pass on **both** sides of the
change, and did. That is what makes them guards rather than evidence.

The two failure texts that are findings rather than confirmations are in §3.1
and §3.2 — they came from moving the call, not from reverting the file.

**Each new case asserts its own preconditions**, which is what keeps them
about the fault:

* `test_a_reply_still_being_spoken_is_not_recorded_silent` asserts `not
  observer.audio_open` **and** `session._speech_pending()` before sending the
  terminal — *"no audio has opened yet, or this is not the fault"*. A test
  that sent the terminal after the PCM had gone out would pass on the old
  guard too, and would prove nothing.
* `test_a_short_reply_cut_only_at_the_terminal_is_not_recorded_silent` sets
  `session.config.tts_first_cut_min_chars = 37` — the live floor, which the
  offline default does not carry — and asserts `not session._speech_pending()`
  before the terminal: *"the cutter must still be holding this reply, or this
  test is not about the flush at the terminal"*. If the cutter ever emits that
  text early, the test says so instead of quietly passing.
* `test_a_terminal_with_no_speaker_attached_is_still_silent` asserts
  `observer._sinks == []` — the `?speak=0` harness socket's shape — so the
  case it guards is the no-sink case and not an accident of setup.
* `test_an_unreadable_pending_read_writes_nothing` asserts the sink still
  received its terminal (`sink.ended == ["final"]`) as well as that nothing
  was written, so "wrote nothing" cannot pass by the frame never arriving.
  Both cases also assert `_stamps(store) == []`: not merely no *value*, no
  *write*.

The two that end in audio also assert the column was written **once** —
`[r["outcome"] for r in _stamps(store)] == ["spoken"]` — so the `'silent'`
write is gone, not hidden behind a correction.

---

## 6. Open items — one live fault and two residual windows

### 6.1 `classify` calls an `error`-ended reply `'spoken'` — LIVE, NOT FIXED

**This is a real defect in the tree, found by this task and deliberately left
in it**, because fixing it is outside task 79's authorised scope. It awaits a
ruling.

`speech_outcome.py:111`:

```python
if not audio_started and emitted_chars <= 0:
    return "silent"
ended_early = any(marker in (why or "").lower() for marker in CANCEL_MARKERS)
if not ended_early:
    return "spoken"
return "cut" if spoken_chars > 0 else "cancelled"
```

`CANCEL_MARKERS` (`speech_outcome.py:83`) is `("cancel", "abort", "barge",
"closed", "interrupt")`. **`"error"` is not among them.** A reply that emitted
text, never started audio and ended `error` therefore takes the
`not ended_early` branch and is classified **`'spoken'`** — a reply nobody
heard one sample of, recorded in the corpus as having been spoken in full.

**Today it is masked only by a race that `note_run_end` happens to win.**
`driven.py:380-391` writes `'cancelled'` from the terminal arm before the
sinks run, and `_write` short-circuits the second write on the `marked` flag
(`speech_outcome.py:301`). The masking is the reason §3.2's ordering fact
exists: the moment the broken-terminal write was deferred with the rest, the
mask lifted and the test read `'spoken'`. So the guard against this fault is
currently **an ordering in a different file**, which is exactly the kind of
thing that breaks silently later.

The ruling needed is whether `"error"` joins `CANCEL_MARKERS`, or whether
`classify` gains a terminal argument. Neither was taken here.

### 6.2 Residual window — a reply QUEUED behind the floor

`_speech_pending` (`session.py:2952`) reads `_current`, `_producing`,
`_queue` and `_audio_pending()`. **It does not read `_queued`.** A reply
waiting on task 30's floor queue holds its text somewhere none of those four
can see: `on_run_end` (`session.py:2131`) takes the `if self._queued:` branch,
stores `self._held_terminal = state` and **returns without calling
`_on_terminal`**, so the cutter is never flushed and the predicate answers
"nothing pending" about a reply that has a whole reply's worth of text.

Its terminal would therefore write `'silent'`.

The fact that would close it is already in the file — `holds_floor()`
(`session.py:2145`) or `_reply_in_progress()` (`session.py:2040`) — and
adding it was not authorised by this brief. **It is not a new hole**: today
`audio_open` usually masks it, because a reply is queued precisely when
*another* reply is audible on the session, and then the guard's first clause
is False. It is not fixed either, and the mask is incidental.

### 6.3 Residual window — a driven socket that has not yet attached

A fast reply whose terminal lands while the Pi is still dialling has **no sink
attached**, and §2's rule makes that `False`, not unknown — by design, because
that is the same state as the `?speak=0` harness socket that will never speak
anything. The two are **indistinguishable at the terminal**: `'silent'` is
written, and the later `audio.end` corrects it.

So the original fault survives, narrowed from "every driven reply whose PCM is
0.5 s out" to "a driven reply whose socket had not attached at all". Closing
it needs a fact the observer does not have — that a driven socket is *expected*
— and no such fact was authorised here. The window is much smaller and the
correction still arrives; it is recorded so that a later reading of the rate
does not attribute the residue to something else.

---

## 7. Receipt, commits and the publish

### 7.1 Whole-tree receipt

Taken by the orchestrator on a **clean** tree at `766e1491`:

```
5937 passed, 12 skipped, 13 deselected, 1 xfailed, 182 warnings in 276.21s
```

Reconciled: baseline **5930** + **7** new cases = **5937**. Skipped,
deselected and xfailed are unchanged from the baseline, so the 7 are the whole
difference and nothing was quietly disabled to reach it.

### 7.2 One failure, recorded

An earlier full run (before the receipt above) showed a single failure:

```
tests/rules/test_perception_mint_crops.py::test_the_crop_costs_the_tick_less_than_a_millisecond
```

A sub-millisecond timing assertion in **perception**, unrelated to anything
this change touches. It passed when run alone and did not recur in the clean
receipt. It is recorded because a failure is recorded the same way a success
is — and because a sub-millisecond wall-clock assertion on a box that is also
serving a robot is a flake waiting to be attributed to the wrong change.

### 7.3 Lint

`ruff check` clean on the changed files.

### 7.4 Commits

| commit | what |
|---|---|
| `74eabaf0` | the fix, the seven tests, `bench/79/` |
| `766e1491` | results 71 and 74's corrections, pushed with it |

Both are on `origin/main`; HEAD at the time of writing is `766e1491` with a
clean tree (`git status --porcelain` empty).

### 7.5 The restart — the publish, with its step line

Taken **2026-09-23T23:57:54Z** on `766e1491`. `git status` clean was read **in
the same call as the restart**, and the three-clause gate was read in that same
call:

| clause | reading |
|---|---|
| 1 — in-flight runs | **0 in-flight of 0** runs since 23:42:54Z |
| 2 — engine-side ERROR runs | **0** |
| 3 — Tier A `/v1/models` | **200** |

Clause 3 is what makes clause 1's zero mean *quiet* rather than *dead engine*;
a zero without it is not a gate reading.

`make units-install` ran: units copied, `daemon-reload`, **nothing enabled and
nothing started**.

Knobs printed in the step line and **confirmed afterwards on the running
process's `environ`**:

```
BRAIN_CLAUSE_TRIM_HEAD=0
BRAIN_VOICE_TTS_FIRST_CUT_CHARS=120
BRAIN_FIRST_CLAUSE_RELEASE=event
BRAIN_CLAUSE_LOOKAHEAD=0
BRAIN_DECODE_PACING=first_clause_hold
BRAIN_FIRST_CLAUSE_MIN_S=2.0
```

`BRAIN_VOICE_TTS_FIRST_CUT_CHARS` is the first cut's character **ceiling**
(`config.py:212`), results 74 Part L's pick. The **floor** §3.1 depends on
comes from `BRAIN_FIRST_CLAUSE_MIN_S=2.0` → 37 characters; the two are
different knobs and are easy to read as one.

pid **3047295 → 3152127**, active. No warnings in the unit's journal since the
restart, and **0 non-terminal runs after it** — no orphan.

```
$ ps -o pid,lstart -p 3152127
    PID                  STARTED
3152127 Wed Sep 23 23:57:56 2026
```

Two seconds after the recorded restart stamp, which is the unit's own start.

---

## 8. Provenance

* **Box**: gx10-1, DGX Spark, Ubuntu 24.04 arm64. Every reading in this file
  is this box's.
* **Code**: `74eabaf0` for the change; all source line numbers cited here were
  opened and verified at `766e1491`, where `driven.py`, `session.py`,
  `speech_outcome.py`, `pacing.py` and `config.py` are unchanged from
  `74eabaf0`.
* **Data**: the live store, opened **read-only**
  (`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`, `uri=True`),
  nothing copied off it, read at **2026-09-23T23:37:32Z**.
* **Queries**: `bench/79/gx10-1/count.py`, `by_day.py`. Outputs:
  `count.json`, `by_day.txt`, `lied.csv`. Where a figure in §4 disagrees with
  `NOTES.md` in the same directory, §4.5.1 says which is right and why.
* **Not carried here**: the literal text of §4.6's re-derivation queries, and
  the "0.7 to 9.7 s" correction latency of §1, which is attributed to the
  working session's reading and has no command in this file.
* **Recorded, not measured here**: §7.1's receipt, §7.2's failure, §7.3's
  lint and §7.5's gate and step line are the orchestrator's readings at the
  stamps they name. §7.5's pid and start time were re-read for this file.
* **No reply text, no clause text and no turn text appears anywhere in this
  file.** The reconstruction is built from run ids, turn ids, timestamps,
  durations and counts only. `tts_trace` rows carry up to 120 characters of
  clause text and none of it was copied into `bench/79/` or into this file.

---

## 9. AUDIT ADDENDUM — 2026-09-24: a third reader, the citations completed, and two more open items

**Added 2026-09-24 07:2x–07:4xZ** (`date -u`, gx10-1), by a protocol audit
against CLAUDE.md's handoff section. **Nothing above this line was rewritten
and nothing was deleted**; the two inline marks in §4.5.3 and §4.6 are
additions of the same date.

Store opened **read-only** (`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`,
`uri=True`) while the brain served on pid 3998410 — a different process from
§7.5's 3152127, and its knobs were **not** read. Nothing was restarted, no
engine was called, and **no clause text, turn text or `turn_cut` `partial` was
selected**: this reader names the trace fields it wants and never
`SELECT json`, which `count.py` does and this one deliberately does not.

### 9.1 What this section is for

§4 is the strongest count in the results tree and it is carried by two named
scripts. The one thing it does **not** carry is §4.6 — a second reader whose
agreement is load-bearing for §4.5.3 and whose queries were never written down.
This section is a **third** reader, written from the schema, run today, and
published with its query.

### 9.2 The third reader, and what it finds

`/tmp` script, reproduced here in full as the query, cut at §4.2's own window
end so the population is the one that was read:

```sql
-- terminals: `runs` holds one row per state TRANSITION (§4.7)
SELECT run_id, state, min(ts) AS ts FROM runs
 WHERE state IN ('FINAL','ABORTED','ERROR','SILENT')          -- UPPER CASE
 GROUP BY run_id;

-- the traces, FIELD BY NAME -- never SELECT json on a text-bearing source
SELECT json_extract(json,'$.run_id')                  AS run_id,
       json_extract(json,'$.session_id')              AS session_id,
       json_extract(json,'$.driven')                  AS driven,
       json_extract(json,'$.reason')                  AS reason,
       json_extract(json,'$.t0_ts')                   AS t0_ts,
       json_extract(json,'$.totals.t_first_chunk_ms') AS first_ms,
       json_extract(json,'$.totals.t_last_sent_ms')   AS last_ms
  FROM ledger
 WHERE source='gateway' AND json_extract(json,'$.event')='tts_trace'
 ORDER BY id;

-- outcomes
SELECT run_id, speech_outcome, session_id FROM turns
 WHERE role='assistant' AND run_id IS NOT NULL;
```

first PCM = `t0_ts` + `first_ms`; last sent = `t0_ts` + `last_ms`; a reply is
**masked** when its terminal falls inside another reply's audible span on the
same session; population cut at `terminal_ts <= '2026-09-23T22:55:50.669Z'`;
live session `reachy` only.

| quantity | §4.2 / §4.3 as published | third reader, 2026-09-24 |
|---|---|---|
| driven replies with a trace and a terminal | **1,760** | **1,760** |
| terminal before the reply's own first PCM, masked excluded | **254** | **254** |
| the same with masked INCLUDED (`lied.csv`'s row count) | 256 | **256** |
| masked live replies | **2** | **2** |
| first PCM after the terminal: min / p50 / max | 0.171 / **0.567** / 6.508 s | **0.171 / 0.567 / 6.508** |
| rate against 1,760 | **14.4 %** | **14.4 %** (254/1,760 = 14.43) |
| replies requiring `t_first_chunk_ms` (§4.5.2's denominator) | 1,568 | **1,568** |
| live replies that made **no sound at all** | §4.5.3's implied **192** | **192** |
| 1,568 + 192 | — | **1,760, exactly** |

**Every headline figure in §4.2 reproduces from a third, independent
reader.** The 254, the 14.4 %, the gap distribution to three decimals and the
two masked replies are the store's, not one script's.

**And §4.5.3's 13 is closed as a puzzle and reopened as a provenance
problem** — see the inline mark at §4.5.3. `by_day.py`'s 1,568 is exactly the
`t_first_chunk_ms`-bearing population and 192 is exactly its complement;
§4.6's 1,562 and 185 are each short, by 6 and 7. Nothing in the store
disagrees with anything else in the store.

**§4.1 reproduces too**, and it is where the trap in §9.5 was found:

```sql
SELECT count(*), min(ts), max(ts),
       sum(json_extract(json,'$.terminal') IS NOT NULL),
       sum(json_extract(json,'$.outcome')='silent')
  FROM ledger
 WHERE source='gateway'
   AND json_extract(json,'$.event')='speech_outcome_set'
   AND ts >= '2026-09-23T22:52:41' AND ts <= '2026-09-23T22:56:45';
-- 6 | 22:52:41.475Z | 22:56:44.538Z | 0 | 0     <- §4.1 exactly
```

**ALL-TIME control, taken in the same call** — 28 stamp rows,
22:52:41.475Z .. 2026-09-24T05:58:10.095Z, **11** carrying a non-null
`terminal`, and exactly **one** reading `'silent'`
(`r8c06ca1e615b`, 2026-09-24T02:50:12.502Z, `terminal: silent`,
`why: terminal silent`). That one is a run whose own terminal state was
`SILENT`, i.e. the word is true of it. **The post-restart population is a
different code path and is not analysed here**; it is recorded so that a later
reader does not mistake a control for a result, and because §6.3's residual
window predicts exactly this kind of row.

### 9.3 The three "task 75 Part A/B" citations, completed

`docs/results/75-gist-in-flight-at-onset.md` **exists as of 2026-09-24** —
760 lines, written for task 75 — so the three citations that pointed at a part
rather than a file can now point at a file, a section and a command.

| here | cited as | complete citation |
|---|---|---|
| `:20` | "task 75 Part A" | results 75 **§4.2** (`:505-524`), the eight deltas printed at `:520` — `+0.410 +0.586 +0.482 +0.582 +0.515 +0.572 +0.567 +0.471 s` — by `bench/75/gx10-1/partB_first_chunk_vs_final.py`, output in `partB-queries.txt` |
| `:351-352` | "task 75 Part A's independently measured 0.41 to 0.59 s over its eight calls" | the same §4.2 and the same eight values |
| `:119` | "task 75 Part B's `speaking_verdict`" | results 75 **§3.3** (`:416-441`): `gist.speaking_verdict` (`gist.py:343`), `REASON_SPEAKING`, and the not-busy verdict list `no_row, schema, ceiling, writer_gone, quiet, speaking` — of which `no_row` is the "missing row reads *not busy*" this file contrasts against. §3.3 records the contrast from its own side, naming this file |

**One correction to the citation itself, not to the number.** The eight deltas
are published in results 75's **Part B correction (§4.2)**, over Part A's eight
calls — not in Part A. "Task 75 Part A" names the population and not the
section that measured it; both line-citations above point at the section.

**And §8's "0.7 to 9.7 s" now has a lead, but still no command.** Results 75
§4.2 carries **0.733 to 9.654 s** from `bench/75/gx10-1/partB_audio_end_vs_gist.py`
— numerically adjacent, and measured from **the gist call's start**, not from
the terminal write this file attributes it to. They are the same reply
population and **not** the same quantity unless the two instants coincide,
which nothing here establishes. Carried as a lead; §8's entry stands.

### 9.4 Still with no command or stamp

| § | figure | what is missing |
|---|---|---|
| §7.1 (`:673`) | the whole-tree receipt **5937 passed, 12 skipped, 13 deselected, 1 xfailed, 182 warnings in 276.21s** | **no command and no stamp on the line.** "Taken by the orchestrator on a clean tree at `766e1491`" is an attribution; the reconciliation 5930 + 7 = 5937 is the only internal check. Results 74 §H.6 and results 77 record the same night's receipts as `uv run pytest -p no:randomly -m "not live and not slow"`, which is the shape, **not this file's record**. **Not re-run**: another agent holds `tests/` and `session.py` (task 91) |
| §7.3 (`:696`) | `ruff check` clean on the changed files | no file list, no ruff version, no stamp. "The changed files" is `driven.py` and `tests/rules/test_speech_outcome.py` by §7.4, which a reader must assemble |
| §7.2 | the earlier single failure in `test_perception_mint_crops.py` | no command, no stamp; recorded, correctly, as a flake with its reasoning |
| §7.5 | the gate's three clauses, the knob confirmation and pid 3047295 → 3152127 | §8 already labels these "recorded, not measured here". The knobs were **not** re-read by this audit; the live brain is pid **3998410** now and that process is gone |
| §1 | the "0.7 to 9.7 s" correction latency | §8 already records it as uncarried; §9.3 adds a lead and no command |

### 9.5 A ledger trap this reader hit, for §4.7

**An ISO-TEXT bound written with a trailing `Z` silently drops every row in its
own boundary second.** `ledger.ts` is `2026-09-23T22:52:41.475Z`; in
`ts >= '2026-09-23T22:52:41Z'` SQLite compares `'.'` (0x2E) against `'Z'`
(0x5A) and the fractional row sorts **below** its own bound:

```
… AND ts >= '2026-09-23T22:52:41Z'  -> 5 stamp rows
… AND ts >= '2026-09-23T22:52:41'   -> 6 stamp rows   <- §4.1's six
```

It belongs beside §4.7's other three because it is the same family as the
lower-case `runs.state` of §4.6: **a filter that returns a clean, plausible,
smaller answer and shows no sign of having filtered.** The zero-belief rule
catches it only if the control window is built with the *same* bound style —
which is the part worth carrying.

---

## 10. TWO MORE OPEN ITEMS — added to §6 by the 2026-09-24 audit

§6 carried the live fault and the two residual windows and **not** the two
faults §4.5 records in this task's own instruments. Both are in committed
artefacts that this file deliberately does not fix. They are listed here so
§6 is the whole list; **nothing is added to them.**

### 10.1 The published bench figures are WRONG and are still in the tree

`bench/79/gx10-1/NOTES.md`'s bench column and `74eabaf0`'s commit message say
**15 lied, 32.6 %, p50 18.152 s, max 123.139 s**. They were computed over all
15 bench rows of the **unfiltered** `lied.csv` instead of the 10 that survive
the exclusion the surrounding prose states. The right figures are
`count.json`'s: **10 of 46 (21.7 %), p50 4.466 s, max 72.716 s, 213.9 s**.
**Not fixed**: `bench/79/` is committed and out of this file's scope, and a
commit message cannot be edited. **The live column is unaffected** and the
headline 254 / 14.4 % / 763.2 s stands. *(§4.5.1.)*

### 10.2 `by_day.py`'s denominator is not `count.py`'s, and §4.3's table is read on it

`by_day.py` has no `audio_open_at_terminal_from_another_reply` check and
`continue`s on a null `t_first_chunk_ms`, so §4.3's daily shares are computed
on **1,568 / 256** against the headline's **1,760 / 254** — re-derived today,
both exact (§9.2). The table's *shape* is unaffected and is all §4.3 is used
for; the individual daily shares are **not** the rate and are not republished
anywhere as it. **Not fixed**, same reason. *(§4.5.2.)*

### 10.3 Thirteen replies, restated

§4.5.3's 13 stays open, now as *"§4.6's two uncarried numbers cannot be
rebuilt"* rather than *"two readers of the store disagree"* — §9.2 shows the
store reconciling to the row. It does not move the rate. *(§4.5.3, and its
2026-09-24 inline mark.)*
