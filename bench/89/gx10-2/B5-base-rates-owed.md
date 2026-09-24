# B.5 base rates — OWED TO gx10-1, not measurable on gx10-2

> ## THREE ERRORS IN THIS FILE, found by gx10-1 when it ran the queries (2026-09-24)
>
> Recorded in place rather than quietly fixed, because each one failed
> **silently** — none raised an error, and two returned plausible-looking rows.
>
> **1. Query 1 asked the wrong table shape, and `mind.intent` leaves no ledger
> row at all.** I read `LEDGER_SOURCE = "intent"` in `route.py:57` and assumed
> it held extraction calls. gx10-1 found `source='intent'` is a **scheduler**
> shape (keys `event`, `ok`, `date`, `expired`, `done`, `due`, `open`), and that
> **no event name containing "intent" exists anywhere in the store.** So the
> live base rate for the false-positive criterion is **not measurable until the
> call is recorded** — which task 90's intent commit now does.
>
> **2. The epoch cutoff returned EVERY row rather than none.** `ts` is `TEXT`,
> and in SQLite text compares greater than any integer, so
> `ts >= strftime('%s','now') - 7*86400` was true for all rows while
> `date(ts,'unixepoch')` was NULL on all of them. gx10-1 caught it with an
> all-time control. The ISO form below is the fix; the lesson is that a
> type-mismatched comparison here widens the window silently instead of
> failing.
>
> **3. `COALESCE(why,'(accepted)')` never fires.** The accepted marker is the
> **empty string**, not NULL. Key on `why = ''`, or on the presence of
> `text`/`outcome`/`armed`/`beat_ids`.
>
> **What gx10-1 measured anyway**, with the corrected queries:
> `reflective_pass` for preoccupation is **452 accepted / 77 rejected all-time**
> (260 / 72 over 7 days), and the **only** rejection reason ever recorded is
> `fewer than two beats resolve`. So results 89's "the gate rejected none of 12"
> is the live behaviour across **529 passes**, not an artefact of the bench —
> and task 90's gate candidates are aimed at the right thing.

**gx10-2 has no store.** `find /home/ryan -maxdepth 5 -name hexapod.db` returns
nothing; this box runs STT, TTS, Tier B and the 1 Hz record, and the brain and
its store live elsewhere. The brief's fallback applies: the queries are written
here and named as owed.

Both are **counts only**. Neither selects `text`, `intent`, `concern` or any
other free-text field, and no ledger `json` is printed — keys are named
individually so nothing of Ryan's leaves the store.

## 1. How often an intent was extracted per admitted utterance, last 7 days

`mind.route` writes ledger rows with `source = "intent"`
(`mind/src/mind/route.py:54,57`). The extraction call itself is
`mind.intent` in the gateway ledger, and `residents.extractable`
(`brain/src/brain/mind_loop/residents.py:260-263`) is the admission gate.

> **CORRECTED 2026-09-24**, after the planning session caught it: the first
> version used `date(ts,'unixepoch')` and `ts >= strftime('%s','now') - 7*86400`,
> which assume an epoch column. **`ledger.ts` is `TEXT`**
> (`store/migrations/0008_ledger_faculty_sources.sql:109`) holding
> `2026-09-24T05:34:33.813Z` (`mind/common.py:232-238`). Both queries below now
> compare as fixed-width ISO strings, which needs no date parsing at all.

```sql
-- admitted utterances that reached the extractor, and how many yielded a
-- non-empty intent, by day, over the last 7 days.
SELECT substr(ts, 1, 10)                                 AS day,
       COUNT(*)                                          AS called,
       SUM(CASE WHEN json_extract(json, '$.intent') IS NOT NULL
                 AND json_extract(json, '$.intent') <> '' THEN 1 ELSE 0 END)
                                                         AS extracted
FROM   ledger
WHERE  source = 'intent'
  AND  ts >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-7 days')
GROUP  BY day
ORDER  BY day;
```

The ratio `extracted / called` per day is the base rate to set beside task 89's
recall of 12/12 and false-positive count on 28 — a bench set is balanced by
construction and the live stream is not, so the live ratio says what fraction of
real traffic the false-positive criterion actually governs.

## 2. `reflective_pass` rows by rejection reason

Every reflective faculty records one `reflective_pass` row per pass, carrying
`faculty`, `family` and a `why` when it rejects
(`preoccupation.py:334-338` via `_record`; the same event is written by
`belief.py:275`, `loom.py:231` and `replay.py:245`).

```sql
-- preoccupation passes by outcome, last 7 days.
SELECT CASE WHEN COALESCE(json_extract(json, '$.why'), '') = ''
            THEN '(accepted)' ELSE json_extract(json, '$.why') END AS why,
       COUNT(*)                                            AS n
FROM   ledger
WHERE  source = 'preoccupation'
  AND  json_extract(json, '$.event')   = 'reflective_pass'
  AND  json_extract(json, '$.faculty') = 'preoccupation'
  AND  ts >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-7 days')
GROUP  BY why
ORDER  BY n DESC;
```

```sql
-- the same across all four reflective faculties, for context on whether
-- preoccupation's rejection profile is unusual.
SELECT json_extract(json, '$.faculty')                     AS faculty,
       CASE WHEN COALESCE(json_extract(json, '$.why'), '') = ''
            THEN '(accepted)' ELSE json_extract(json, '$.why') END AS why,
       COUNT(*)                                            AS n
FROM   ledger
WHERE  json_extract(json, '$.event') = 'reflective_pass'
  AND  ts >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-7 days')
GROUP  BY faculty, why
ORDER  BY faculty, n DESC;
```

**Window:** 7 days ending at the time of the query; state the exact bounds and
the row count with the result, because a window that straddles a restart or a
quiet night is not comparable to one that does not.

**What these are for:** task 89 scores the model on a balanced synthetic set.
These say how often the two gates actually fire in production, which is what
turns a per-item score into an expected rate of wrong output reaching Ryan.
Without them, 0/28 false positives is a property of the set, not of the robot.
