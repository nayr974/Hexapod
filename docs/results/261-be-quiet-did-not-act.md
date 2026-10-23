# 261: "Be quiet" did not act — what the dismissal rows say about the 20:04Z exchange

Box: gx10-1. A READ. No code changed, nothing was sent to the live session, no
restart, no store write, no request to the robot. Brief:
`docs/tasks/261-be-quiet-did-not-act.md`, read from `origin/main` at
`8f22b324071d1f695a62341c87166e9f67bbefd3`.

**The one-line answer.** The logic is deployed and it ran. It was asked on both
candidates and the engine answered `unclear` both times, at top_p 0.4668 and
0.5125 against a floor of 0.55. Nothing closed and nothing withdrew, because
`unclear` is not in the acting set and neither probability cleared the floor.

Serves `docs/architecture/personality.md` section 3 (3.3 answering, the
dismissal and `withdrawn`). **No audit row moved and none should:** 261 is a
read of rows already written by live code; it lands no faculty and changes no
status. The one question this read leaves open is RYAN-DECISIONS 105, which was
already ASKED in `8f22b324` and is his to rule.

## Provenance of every figure

- `measured here` — run by this agent on gx10-1 in the window stated beside it.
- `relayed` — taken from the brief or from the orchestrator and not re-derived.

The store was opened READ-ONLY on every query:
`sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'`. The
read-only open succeeded on the WAL on every call (exit 0 printed and read in
the same call). No `VACUUM`, no checkpoint, no `.recover`, no write.

**The store is LIVE and growing, so every denominator below carries the time it
was read.** Two counts of the same population taken 84 s apart differ by 3
(section "My own faults", item d); they are reported as two stamped readings
and not reconciled into one number.

`brain.log` was not read at all: the five steps were answerable from the store,
`/health` and the source, and the log carries transcripts.

Rows carry LENGTHS ONLY throughout. No `turns.text`, no `tts_trace` clause
text, no `turn_cut.partial`, no `decisions[].intent`, no agenda subject, no
`$.opening` value, no dismissal phrase. The `social.opening`/`social.initiate`
`opening` field is reported as a character count only.

### Is it deployed, and was the running code the code I read?

`measured here`, read 2026-10-23T20:15:31Z, box clock `TZ=UTC`:

```
ps -o lstart=,etimes=,comm= -p 4125514
  -> Fri Oct 23 15:50:05 2026   15924 brain
systemctl --user show brain -p ExecMainStartTimestamp --value
  -> Fri 2026-10-23 15:50:06 UTC
```

The child holding the store is pid **4125514**, `comm=brain`, found as the
`comm=brain` child of MainPID 4125510 (the `uv run` wrapper) by `pgrep -P`. It
started **2026-10-23T15:50:05Z**, which is 4 h 14 min before the 20:04:32
exchange. The same process's own counter says the ask ran on it:
`/health.social.decision.questions.dismissal.asked = 2`.

The live tree `/home/ryan/Repos/Hexapod`, `measured here` 20:14Z:

```
git rev-parse HEAD                                  -> af114bc5de3cb4d996cc2d51c7969259f45fcf3c
git merge-base --is-ancestor HEAD origin/main       -> exit 0
git rev-list --count HEAD..origin/main              -> 2
git merge-base --is-ancestor 7c39eba1 HEAD          -> exit 0
git status --porcelain -- brain/                    -> (empty)
git diff --stat HEAD origin/main -- \
  brain/src/brain/social/addressing.py \
  brain/src/brain/turn/gates.py \
  brain/src/brain/social/rows.py \
  brain/src/brain/decision/questions.py             -> (empty), exit 0
```

The live tree is 2 commits behind `origin/main` but **the four files every
citation below names are byte-identical between the running tree and the
record**, and the working tree is clean under `brain/`. So each `file:line` is
true of both the code that ran at 20:04 and the record on origin. Every
citation in this file was re-read in the hour it is cited from.

One caveat on a relayed hash: the brief says 253's dismissal "is LIVE at
`7c39eba1`". `git log -1 --format='%h %cI %s' 7c39eba1` reads
`7c39eba1 2026-10-23T07:02:45+00:00 252/251: four_gates tells no-docker from
no-container from stopped, …` — so `7c39eba1` is the tree state at which the
dismissal is live, **not** 253's own landing commit. What matters is the
ancestry check above, which exits 0.

### A path in the brief that does not exist

`relayed` → corrected `measured here`. The brief's "Where things are" names
`brain/src/brain/social/gates.py`. That file is ABSENT:

```
ls brain/src/brain/social/
  -> addressing.py bid.py decide.py __init__.py l4.py moment.py perform.py
     rows.py scene.py submit.py  (+ __pycache__)
```

The dismissal and addressing gate writer is **`brain/src/brain/turn/gates.py`**
(`grep -rn "_dismissal_confirmed" --include=*.py brain/src` →
`brain/src/brain/turn/gates.py:2218,2804`). Everything the brief attributes to
`social/gates.py` is in `turn/gates.py`, and it is read there below.

---

## Step 1 — the `social.dismissal` rows

### 1a. The event name was censused BEFORE anything was filtered on it

`measured here`, read 2026-10-23T20:10:22Z. Full output:
`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/b261-agent/01-census.txt`

The writer was read first, not guessed. `brain/src/brain/turn/gates.py:2908`
writes `"source": rows_mod.SOURCE` with `"event": rows_mod.DISMISSAL_EVENT`;
`brain/src/brain/social/rows.py:19` declares `SOURCE = "social"` and
`rows.py:539` declares `DISMISSAL_EVENT = "social.dismissal"`. So the census
keys are `source='social'` and `$.event`.

```sql
SELECT json_extract(json,'$.event') AS ev, COUNT(*) AS n
  FROM ledger WHERE source='social' GROUP BY 1 ORDER BY n DESC;
```

All-time, `source='social'`, 16 named buckets and **no NULL bucket**
(denominator: the whole `source='social'` population; `ledger` all-time is
2,849,585 rows, read 20:10:22Z):

| `$.event` | n | | `$.event` | n |
|---|---|---|---|---|
| social.gaze_policy | 26066 | | social.decision | 650 |
| social.l4 | 7595 | | **social.addressing** | **268** |
| social.act | 6389 | | agenda.expired | 93 |
| social.opening | 4770 | | agenda.raised | 85 |
| social.initiate | 3998 | | agenda.created | 17 |
| social.openness | 2847 | | **social.dismissal** | **2** |
| agenda_collect | 2330 | | | |
| social.submit | 2135 | | | |
| social.outcome | 1862 | | | |
| social.focus | 1734 | | | |

**`social.dismissal` is 2 rows ALL-TIME, and both are inside this window.** The
window census (`ts >= '2026-10-23T20:04:00' AND ts < '2026-10-23T20:05:30'`,
all sources, 40 buckets) returns `social|social.dismissal|2` and
`social|social.addressing|1`.

### 1b. The time filter, and the trap it avoids

The filter is the **`ts` TEXT column against an ISO string** on every query in
this file. The reason, confirmed `measured here` in the same call as the rows:

```sql
SELECT ts, typeof(ts), typeof(json_extract(json,'$.at')),
       typeof(json_extract(json,'$.ts')), writer
  FROM ledger WHERE source='social'
   AND json_extract(json,'$.event')='social.dismissal';
```

| ts | typeof(ts) | typeof($.at) | typeof($.ts) | writer |
|---|---|---|---|---|
| 2026-10-23T20:04:40.757Z | text | **null** | text | brain.turn.gates |
| 2026-10-23T20:04:31.957Z | text | **null** | text | brain.turn.gates |

`$.at` does not exist on these rows at all, so a numeric comparison on it would
have returned nothing and read as "no rows". The row's own `$.ts` is a separate
text stamp set by `_addressing_stamp(wall)` at `turn/gates.py:2912`, ~195 ms and
~97 ms earlier than the `ts` column — the column is the append time, `$.ts` the
decision time.

### 1c. The two rows, key by key

`measured here`, read 2026-10-23T20:10:38Z, window
`ts >= '2026-10-23T20:04:00' AND ts < '2026-10-23T20:05:30'`. Denominator: **2
of 2 rows in the window, which is 2 of 2 all-time** (the unbounded control ran
in the same call and also returned 2). Every key read with
`json_each(l.json) j` and `j.type` — **never** `json_type(j.value)`, which
errors "malformed JSON" on every string member:

```sql
SELECT l.ts, j.key AS k, j.type AS t, j.value AS v
  FROM ledger l, json_each(l.json) j
 WHERE l.source='social' AND json_extract(l.json,'$.event')='social.dismissal'
 ORDER BY l.ts, j.key;
```

| field | row A — "Not now, Reachy" | row B — "Be quiet" |
|---|---|---|
| `ts` (column) | 2026-10-23T20:04:31.957Z | 2026-10-23T20:04:40.757Z |
| `$.ts` (decision) | 2026-10-23T20:04:31.762Z | 2026-10-23T20:04:40.660Z |
| `$.phrase_index` | 1 | 0 |
| `$.chars` | 16 | 9 |
| `$.who` | speaker_1 | speaker_1 |
| **`$.verdict`** | **unclear** | **unclear** |
| **`$.p`** | **0.466834628868182** | **0.512487497140692** |
| `$.ms` | 194 | 97 |
| `$.fallback` | **null** (type null) | **null** (type null) |
| **`$.withdrew`** | **false** | **false** |
| `$.for_s` | null | null |
| `writer` | brain.turn.gates | brain.turn.gates |

The phrase is reported as its INDEX only, per `rows.py:541` ("never the phrase
and never the sentence"); `$.chars` 16 and 9 are the utterance lengths and
match the `turns` rows in step 2.

### 1d. The brief's two key names are ABSENT paths, not zeros

`relayed` → `measured here`. Step 1 asks for `$.chosen` and `$.consumed`. The
writer does not spell them that way. `turn/gates.py:2918` writes
`rows_mod.DISMISSAL_VERDICT` and `:2921` writes `rows_mod.DISMISSAL_WITHDREW`;
`rows.py:558` declares `DISMISSAL_VERDICT = "verdict"` and `rows.py:560`
`DISMISSAL_WITHDREW = "withdrew"`. Proved against the rows rather than asserted:

```sql
SELECT ts, typeof(json_extract(json,'$.chosen'))   AS t_chosen,
           typeof(json_extract(json,'$.consumed')) AS t_consumed,
           typeof(json_extract(json,'$.verdict'))  AS t_verdict,
           typeof(json_extract(json,'$.withdrew')) AS t_withdrew
  FROM ledger WHERE source='social'
   AND json_extract(json,'$.event')='social.dismissal' ORDER BY ts;
```

Both rows: `t_chosen = null`, `t_consumed = null`, `t_verdict = text`,
`t_withdrew = integer`. Read 20:14:40Z, denominator 2 of 2.

`$.chosen` and `$.consumed` are **ABSENT paths** on these rows. A reader
following the brief's spelling would have read NULL on rows that carry the
value and could have published "the engine gave no answer".

### 1e. Was the engine asked, what did it answer, did it clear 0.55?

**Asked: yes, twice, once per candidate.** `_dismissal_confirmed`
(`turn/gates.py:2804`) writes a row on every candidate, confirmed or not
(`:2823` "The row is written on EVERY candidate"). Two candidates, two rows.
The ask is unconditional on a candidate — there is no knob that could have
turned it off, and `turn/gates.py:2843` shows the only skips are
`index is None` (no candidate) and `self.ask_dismissal is None` (would have
written `fallback='not_bound'`).

**It answered, both times.** `$.fallback` is type `null` on both rows, and the
code reaches a null fallback only on the branch at `turn/gates.py:2868-2879`,
where `decision` is a real `Decision` object: every other branch writes a
non-null string (`not_bound` at `:2845`, the exception class name at `:2857`,
the asker's own reason string at `:2866`, `no_answer` at `:2877`). `$.ms` 194
and 97 are the round trips. So this was not a timeout, not an unreachable
service, not "no decision client", and not `no_answer`.

**What it answered: `unclear`, both times.** `$.verdict` is the engine's RAW
label, taken straight from `decision.chosen` at `turn/gates.py:2875` and
written independently of the floor. `unclear` is a declared option:
`brain/src/brain/decision/questions.py:137-139` declares
`DISMISSAL_YES = "dismissal"`, `DISMISSAL_NO = "not_dismissal"`,
`DISMISSAL_UNCLEAR = "unclear"`.

**Did it clear 0.55: no, neither.** 0.466834628868182 and 0.512487497140692 are
both under 0.55. The floor as the running child reads it is in step 4.

**And there are TWO independent refusals on each row, not one.**
`turn/gates.py:2869-2873` calls
`questions.consume(decision, min_p=self.config.dismissal_min_p, allowed=questions.DISMISSAL_WITHDRAWING)`.
`consume` (`questions.py:278-310`) tests them in this order:

1. `cleared = decision.clears(min_p)`; `if not cleared: return None` (`:306`).
   **Both rows fail here** — 0.4668 and 0.5125 are under 0.55.
2. `if allowed is not None and decision.chosen not in allowed: return None`
   (`:308`). **Both rows would also fail here** —
   `questions.py:159` declares `DISMISSAL_WITHDRAWING = frozenset({DISMISSAL_YES})`,
   i.e. `{"dismissal"}` alone, and `questions.py:155-157` says it in words:
   "`not_dismissal` and `unclear` are outside this set, so a hedge and a denial
   take the same path as no answer at all, which is the path that leaves the
   robot talking."

So the floor is the FIRST gate each answer failed, and the acting set is a
second, independent gate it would have failed anyway. **Raising or lowering the
floor alone would not have changed either outcome**, because `unclear` can never
be consumed whatever the floor is. That is what the rows say; the design choice
is not this read's to make.

`$.withdrew` false on both rows is `consumed=chosen is not None` at
`turn/gates.py:2878`, i.e. `consume` returned None — exactly as the two clauses
above predict. `$.for_s` null follows at `turn/gates.py:2922-2924`, which writes
`WITHDRAW_S` only when `consumed` is true.

---

## Step 2 — `social.addressing` transitions and the three turns' gate rows

### 2a. The transitions

`measured here`, read 2026-10-23T20:11:18Z. Output:
`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/b261-agent/03-addressing.txt`

In the window `ts >= '2026-10-23T20:04:00' AND ts < '2026-10-23T20:05:30'`
there is **exactly one** `social.addressing` row (denominator: 1 of 1 in the
window; 268 all-time). Read key-by-key with `json_each(...).type`:

| key | type | value |
|---|---|---|
| ts (column) | — | 2026-10-23T20:04:31.957Z |
| `$.from` | text | **open** |
| `$.to` | text | **open** |
| `$.reason` | text | **name** |
| `$.token` | text | **reachy** |
| `$.roster` | text | **fresh** |
| `$.who` | text | speaker_1 |
| `$.chars` | integer | 16 |
| `$.overheard` | integer | 0 |

Widened to 20:00:00–20:10:00 for context, 4 rows of 4:

| ts | from | to | reason | token | roster | chars |
|---|---|---|---|---|---|---|
| 20:01:39.632Z | closed | opening | arrival | | | 0 |
| 20:01:47.962Z | opening | open | name | robot | fresh | 8 |
| **20:04:31.957Z** | **open** | **open** | **name** | **reachy** | **fresh** | **16** |
| 20:05:55.732Z | open | closed | **departure** | | | 0 |

**"Be quiet." and "Thank you." produced NO transition row.** That is not a
missing row: `rows.py:482-485` says the common case, "an utterance admitted
inside an open conversation — changes no state and writes no row, and reading
that as a transition reason would invent an event per turn." The state was
already `open`, so there was nothing to transition.

All-time `$.reason` census over all 268 rows (read 20:11:18Z):

| reason | n |
|---|---|
| remark | 149 |
| silence | 82 |
| departure | 17 |
| name | 7 |
| arrival | 7 |
| reply | 4 |
| decay | 2 |

**`dismissal` is ABSENT: 0 of 268 all-time.** Query:

```sql
SELECT COUNT(*) FROM ledger WHERE source='social'
   AND json_extract(json,'$.event')='social.addressing'
   AND json_extract(json,'$.reason')='dismissal';
```

→ **0**, read 20:14:20Z, against the 268-row denominator. `ADDRESSING_BY_DISMISSAL`
is declared at `rows.py:462` and set only by the `_close` at
`social/addressing.py:401-409`. **No conversation has ever been closed by a
dismissal on this box since the row existed.**

### 2b. There is no per-turn `why` ROW — the `why` lives on the gate row

`why` is **not** in `ADDRESSING_ROW_KEYS` (`rows.py:514-519`: from, to, reason,
who, token, chars, roster, overheard). `rows.py:487-491` separates the two
vocabularies deliberately: a `reason` is why the STATE changed, a `why` is why
one UTTERANCE was admitted.

The `why` reaches the store only inside the **per-turn gate row**, which the
census found in the **NULL `$.event` bucket** of `source='gateway'`: 5 rows in
the window carrying the string `addressing`. Its real discriminator is
`$.kind`, and `$.kind = 'gate'` on 4662 of 4662 such rows all-time (read
20:12:21Z) — so the NULL `$.event` bucket is a single row type, not a mixture.
`writer = brain.turn.gates` on all five. The `why` is written at
`turn/gates.py:2780` into `detail["why"]` and at `:2790`/`:2793` into the
Ruling verdict string `addressing:<why>`, which lands in the row's `$.trace`
array.

### 2c. The three turns

`measured here`, read 2026-10-23T20:12:21Z, window
`ts >= '2026-10-23T20:04:00' AND ts < '2026-10-23T20:05:30'`, denominator **5
of 5 gate rows in the window**:

```sql
SELECT ts, json_extract(json,'$.kind') AS kind, json_extract(json,'$.admit') AS admit,
       json_extract(json,'$.detail.addressing.from')   AS a_from,
       json_extract(json,'$.detail.addressing.to')     AS a_to,
       json_extract(json,'$.detail.addressing.why')    AS a_why,
       json_extract(json,'$.detail.addressing.who')    AS a_who,
       json_extract(json,'$.detail.addressing.token')  AS a_token,
       json_extract(json,'$.detail.addressing.roster') AS a_roster,
       json_extract(json,'$.detail.addressing.overheard') AS a_oh,
       json_extract(json,'$.detail.addressing.window_left_s') AS a_left
  FROM ledger
 WHERE source='gateway' AND json_extract(json,'$.event') IS NULL
   AND ts >= '2026-10-23T20:04:00' AND ts < '2026-10-23T20:05:30' ORDER BY ts;
```

and, separately, the trace members restricted to the pattern
`j.value LIKE 'addressing:%'` (a pattern narrower than its subject, so the
count is the population and not a pool):

```sql
SELECT l.ts, j.value AS verdict FROM ledger l, json_each(l.json,'$.trace') j
 WHERE l.source='gateway' AND json_extract(l.json,'$.event') IS NULL
   AND l.ts >= '2026-10-23T20:04:00' AND l.ts < '2026-10-23T20:05:30'
   AND j.value LIKE 'addressing:%' ORDER BY l.ts;
```

| gate row ts | from | to | **why** | token | roster | admit | trace verdict | overheard | window_left_s |
|---|---|---|---|---|---|---|---|---|---|
| 20:04:23.205Z | open | open | open | robot | fresh | **true** | `addressing:open` | 0 | NULL |
| **20:04:32.098Z** | open | open | **name** | reachy | fresh | **true** | `addressing:name` | 0 | NULL |
| **20:04:40.877Z** | open | open | **open** | reachy | fresh | **true** | `addressing:open` | 0 | NULL |
| **20:04:46.597Z** | open | open | **open** | reachy | fresh | **true** | `addressing:open` | 0 | NULL |
| 20:05:20.832Z | open | open | open | reachy | fresh | **true** | `addressing:open` | 0 | NULL |

The three turns the brief names are rows 2, 3 and 4. `admit = true` on **5 of
5**. `$.detail.addressing.overheard` is **0 on 5 of 5** — nothing in this
window was overheard.

### 2d. The three turns' lengths — lengths only, no text

`measured here`, read 2026-10-23T20:13:45Z, window
`ts >= '2026-10-23T20:04:20' AND ts < '2026-10-23T20:05:30'`, every row
returned (denominator 10 of 10). `LENGTH(text)` only; `text` was never
selected:

| ts | id | role | source | chars | spoken_ms |
|---|---|---|---|---|---|
| 20:04:23.206Z | 10909 | user | voice | 10 | |
| 20:04:24.516Z | 10910 | assistant | | 42 | 1420 |
| **20:04:32.099Z** | **10911** | **user** | **voice** | **16** | |
| 20:04:33.330Z | 10912 | assistant | | 42 | 1420 |
| **20:04:40.878Z** | **10913** | **user** | **voice** | **9** | |
| 20:04:42.185Z | 10914 | assistant | | 36 | 1200 |
| **20:04:46.598Z** | **10915** | **user** | **voice** | **10** | |
| 20:04:47.869Z | 10916 | assistant | | 33 | 1040 |
| 20:05:20.832Z | 10917 | user | voice | 52 | |
| 20:05:23.701Z | 10918 | assistant | | 104 | 5190 |

The three turns: **16, 9 and 10 characters**, all `source='voice'` — i.e. all
three were stored as HIS turns, none as `overheard`. The lengths match
`social.dismissal.$.chars` (16 and 9) on the two candidate rows, which is an
independent join between the two writers.

**This is a second, independent instrument for step 5.** `source` on
`turns.10915` ("Thank you.") is `voice`, not `overheard`. Per CLAUDE.md the
`overheard` source is a distinct value, and the addressing gate's overhear path
(`social/addressing.py:453-459`, `overhear=True`) is the only thing that
produces it on this path. So two writers agree the turn was admitted, not
overheard.

Each of the three was answered, 1.2–1.3 s later: 10912 (42 ch, 1420 ms spoken),
10914 (36 ch, 1200 ms), 10916 (33 ch, 1040 ms).

### 2e. `cannot_tell:*` — ABSENT

`measured here`, read 2026-10-23T20:12:21Z. All-time census of the gate row's
`why`, denominator **4662 gate rows at that instant**:

```sql
SELECT json_extract(json,'$.detail.addressing.why') AS why, COUNT(*) n FROM ledger
 WHERE source='gateway' AND json_extract(json,'$.event') IS NULL
 GROUP BY 1 ORDER BY n DESC;
```

| why | n |
|---|---|
| **NULL** | **4510** |
| overheard | 76 |
| open | 65 |
| name | 7 |
| reply | 4 |

The NULL bucket is the largest, so it is named first and it classifies nothing:
those are gate rows written before the addressing detail existed (or with the
gate off), not turns with an empty `why`. The classified population is
**152 of 4662**.

Over all 4662: **`cannot_tell:*` is ABSENT (0), `closed` is ABSENT (0),
`in_flight` is ABSENT (0)**. The declared vocabulary is `in_flight`, `open`,
`closed`, `overheard`, `cannot_tell` (`rows.py:498-506`), so three of five
words have never been written. For this window specifically, the roster was
`fresh` on 5 of 5 rows, so the fail-open `cannot_tell` branch
(`social/addressing.py:442-451`, `word in ROSTER_CANNOT_TELL`) was not reached
and could not have been: `fresh` is not in that set. **The roster could tell.**

### 2f. The clause order, re-read at the moment of citing

`measured here` 20:14Z, `brain/src/brain/social/addressing.py`, the live tree
and byte-identical to `origin/main`. `step_voice` begins at line **333**. Its
clauses, in source order:

| line | clause | result |
|---|---|---|
| 369 | `if in_flight:` | `why=in_flight` |
| **375** | **`if token is not None:`** | **`_open(reason=ADDRESSING_BY_NAME, token=token)`** |
| **398** | **`if dismissal_confirmed and dismissal_candidate_in(text) is not None:`** | **`_close(reason=ADDRESSING_BY_DISMISSAL, admit=True)`** |
| 409 | `if state.open:` | `why=open` |
| 412 | `if state.opening:` | reply, or close by `silence` then re-judge |
| 442 | `if word in ROSTER_CANNOT_TELL:` | `why=cannot_tell:<word>` |
| 453 | fallthrough | `why=overheard`, `admit=False`, `overhear=True` |

**The brief's premise holds: the NAME clause at 375 does run before the
dismissal clause at 398.** `relayed` and now confirmed `measured here`.

**But the clause order was not operative on this exchange, and the rows say
so.** The dismissal clause at 398 requires `dismissal_confirmed` to be true,
and `_dismissal_confirmed` returned **False on both candidates** —
`$.withdrew` false and `$.verdict` `unclear` on 2 of 2 rows (step 1c), and
`consume` returning None on both (step 1e). With the two clauses in the
opposite order, "Not now, Reachy." at 20:04:32 would have fallen through 398
unchanged and taken the NAME branch at 375 anyway. Brief 260's amendment 2 is
a real fix to a real ordering, and it is not the reason this exchange went the
way it did. Stated as what the rows say; no fix is proposed here.

---

### 2g. The index-0 hazard gx10-2 raised, censused here: real in shape, zero instances

*Hazard relayed from gx10-2, 2026-10-23 20:2xZ, out of brief 260. The census
and the control below are measured here.*

`dismissal_candidate_in` returns `int | None`
(`brain/src/brain/social/addressing.py:274`) and its first phrase is index
**0**, so a caller written `if dismissal_candidate_in(text):` would silently
exempt the first phrase in the list. **"Be quiet." is phrase index 0** (§1c),
so this exchange is the hazard's exact subject: if any live caller tested the
return value truthily, the one sentence Ryan actually used would be the one
sentence never asked about.

Censused 2026-10-23T20:24Z over every occurrence of the name in `brain/`,
`perception/`, `mind/`, `body/` and `tests/` — **8 call sites, 0 truthy
tests**:

| site | form | exempts index 0? |
|---|---|---|
| `brain/src/brain/social/addressing.py:398` | `if dismissal_confirmed and dismissal_candidate_in(text) is not None:` | no |
| `brain/src/brain/turn/gates.py:2826` → `:2839` | `index = ...` then `if index is None: return False` | no |
| `tests/rules/test_social_dismissal.py:168` | `is not None` | no |
| `tests/rules/test_social_dismissal.py:187` | `== index`, parametrised, so index 0 is asserted by value | no |
| `tests/rules/test_social_dismissal.py:196` | `is None` | no |
| `tests/rules/test_social_addressing.py:319` | `is None` | no |
| `tests/rules/test_social_addressing.py:336` | `is not None` | no |
| `tests/rules/test_social_addressing.py:356` | `is not None` | no |

Two further occurrences are not calls: the export at `addressing.py:55` and a
prose mention in a comment at `turn/gates.py:2809`. Denominator: 10
occurrences, 8 of them calls, 8 of 8 using an identity test against `None`.

**The rows are the positive control, and they are stronger than the census.**
The "Be quiet." row carries `phrase_index=0` with `ms=97` and
`p=0.512487497140692` (§1c): the engine WAS asked about index 0 and it DID
answer. So the truthy-test fault is not merely absent from the source — it is
contradicted by the one measurement in this window that could have exhibited
it. A census of call sites could have missed a caller; a row that exists
cannot be produced by a path that was skipped.

**Why this is recorded in a read that found no defect.** The hazard is a real
property of the function's return type and will be true of the next caller
written against it; what this section establishes is that it has **no instance
today**, with the denominator that makes that a reading rather than a hope.

**WHICH ARM REDS THE REWRITE, corrected twice and the second correction is of
a correction.** This section first said `== index` at
`test_social_dismissal.py:187` is the arm that would red if a caller were
rewritten truthily. **That was wrong, and gx10-2 was right to say so:**
`test_A_CANDIDATE_IS_ITS_INDEX_IN_THE_LIST_AND_NEVER_ITS_TEXT` asserts the
FUNCTION's return, so no rewrite of a CALLER can red it. Its `("be quiet", 0)`
parameter pins the function's contract — index 0 asserted by value — and
nothing downstream of it.

**But gx10-2's replacement claim is wrong in the other direction**, and it is
corrected here rather than accepted, because a peer's correction is not
evidence either: it said the arm that would red is the one brief 260 adds
(`test_THE_FIRST_DISMISSAL_PHRASE_IS_INDEX_ZERO_AND_ZERO_IS_NOT_ABSENT`).
**Four arms already red that rewrite today**, each driving a caller with the
index-0 phrase. Mutation stated, then the arms that catch it, re-read
2026-10-23T20:3xZ:

*Mutation A — `addressing.py:398` rewritten `if dismissal_confirmed and
dismissal_candidate_in(text):`*
* `tests/rules/test_social_addressing.py:292`
  `test_EACH_LIVE_DISMISSAL_PHRASE_CLOSES_AN_OPEN_CONVERSATION`, whose
  parametrise at `:290` leads with `"be quiet"`, drives
  `say(opened(), "be quiet please", dismissal_confirmed=True)` at `:300` —
  that is `step_voice`, the real caller — and asserts the transition reason is
  `ADDRESSING_BY_DISMISSAL` and the state CLOSED at `:302-303`. Index 0 is
  falsy, the clause is skipped, the conversation stays open: **RED**.

*Mutation B — `turn/gates.py:2839` rewritten `if not index: return False`*
* `tests/rules/test_social_dismissal.py:276`, `:293` and `:306` each
  `await drive(stack, "be quiet")` through the real gate and then read
  `dismissal_rows(store)[-1]`. The mutation returns before `_dismissal_row`
  is written, so the list is empty and the subscript raises: **RED ×3**, and
  `:306`'s arm reds on the one row whose whole point is that an unasked engine
  must still leave a named row.

**EVERY LINE NUMBER IN THIS SUBSECTION IS TRUE OF `origin/main` AT
`8f22b324`, WHICH IS ALSO THE LIVE TREE**, re-derived against
`git show origin/main:` at the moment of writing rather than read from the
checkout. This is said because the two boxes cited the SAME arm 16 lines
apart and neither was wrong: gx10-2 reads
`test_social_addressing.py:308` with its parametrise at `:306`, from its
gates260 working tree `7b742897`, where brief 260's own additions sit above
this test and shift it down; here the def is `:292` and the parametrise
`:290`. The three gate-path arms agree exactly (`:276`, `:293`, `:306` in
`test_social_dismissal.py`), which is the tell — 260 touches the addressing
tests and not the dismissal ones. **A citation can be right in an unlanded
tree and stale in the record the moment that tree lands**, so the tree is
named beside the numbers and a reader after 260 lands should re-derive rather
than assume a typo.

So 260's new arm is not the first pin of this property; it is the first pin
that **names** it, and that is worth having — the four above red for reasons
that read as "the dismissal stopped working" rather than "index 0 was treated
as absent", which is the difference between a pin and a diagnosis. **The
positive control is still the strongest of the three**, and both boxes agree
on that: a census can miss a caller and an arm can red for the wrong reason,
but a row carrying `phrase_index=0` cannot be produced by a path that was
skipped.

## Step 3 — did `Moment.withdraw` run, and the robot's bids after 20:04:42Z

### 3a. It did not run. Six instruments, each with its denominator

`WITHDRAW_S = 1800.0` (`brain/src/brain/social/addressing.py:84`), so a
withdrawal taken at 20:04:42Z would still have been live until 20:34:42Z.

1. **`social.dismissal.$.withdrew` true: 0 rows.** Denominator 2 of 2 all-time.
   ```sql
   SELECT COUNT(*) FROM ledger WHERE source='social'
      AND json_extract(json,'$.event')='social.dismissal'
      AND json_extract(json,'$.withdrew') = 1;   -- -> 0
   ```
   Read 20:14:20Z.
2. **`social.dismissal.$.for_s` non-null: 0 rows.** Denominator 2 of 2
   all-time, using `typeof()` for the NULL claim rather than a value compare:
   ```sql
   SELECT COUNT(*) FROM ledger WHERE source='social'
      AND json_extract(json,'$.event')='social.dismissal'
      AND typeof(json_extract(json,'$.for_s')) <> 'null';   -- -> 0
   ```
   Read 20:14:20Z. `for_s` is written only when `consumed` is true
   (`turn/gates.py:2922-2924`), so a non-null `for_s` is the store-side proof a
   withdrawal was taken. There has never been one.
3. **`social.openness.$.why` = `withdrawn`: ABSENT, 0 of 2847 all-time.** Read
   20:14:20Z:
   ```sql
   SELECT json_extract(json,'$.why') AS why, COUNT(*) n FROM ledger
    WHERE source='social' AND json_extract(json,'$.event')='social.openness'
    GROUP BY 1 ORDER BY n DESC;
   ```
   | why | n |
   |---|---|
   | focus | 2582 |
   | nobody_present | 191 |
   | below_edge | 52 |
   | rest | 25 |

   No NULL bucket; 2850 classified against a 2847-row census taken four minutes
   earlier (the store grew — see faults, item d). `OPENNESS_WHY_WITHDRAWN =
   "withdrawn"` is declared at `rows.py:400` and set at
   `brain/src/brain/social/moment.py:1675`, reached only when `withdrawn_who`
   is truthy (`moment.py:1626`). **It has never fired.**
4. **`/health.social.moment.withdrawn` = `[]`**, `measured here`
   2026-10-23T20:12:36Z, `curl -s --max-time 10 localhost:18792/health`, HTTP
   200, 27213 bytes. This is a **positive control**, not a decayed reading: it
   was taken 7 min 54 s after 20:04:42Z, well inside the 1800 s a real
   withdrawal would still have covered. `moment.py:1742-1743` shows the field is
   built from `self._withdrawn` with the seconds remaining, so a live
   withdrawal would have appeared with ~1322 s left.
5. **`state.social.moment.$.withdrawn` = `{}`** (typeof text), `updated_at`
   2026-10-23T20:13:56.826Z. Same positive-control argument, 9 min 15 s in.
6. **`social.addressing.$.reason` = `dismissal`: 0 of 268 all-time** (step 2a).
   `_close(reason=ADDRESSING_BY_DISMISSAL)` at `social/addressing.py:401` is the
   only caller of the withdrawal on this path, so no such row means no close
   and therefore no withdrawal.

**`Moment.withdraw` did NOT run. ABSENT, with the queries above — not zero.**
Six instruments, and they do not share one input: two are the decision writer's
own fields, one is a different event's census, two are live published state read
inside the window, one is the transition writer.

### 3b. The robot's bids after 20:04:42Z

`measured here`, read 2026-10-23T20:16:20Z, window
`ts >= '2026-10-23T20:04:42' AND ts < '2026-10-23T20:34:42'` — the exact 1800 s
a withdrawal would have covered. Lengths only.

**The robot spoke 4 times, and every one was prompted.** `turns` rows, 21 of 21
in the window:

| ts | id | role | source | chars | spoken_ms |
|---|---|---|---|---|---|
| 20:04:42.185Z | 10914 | assistant | | 36 | 1200 |
| 20:04:46.598Z | 10915 | user | voice | 10 | |
| 20:04:47.869Z | 10916 | assistant | | 33 | 1040 |
| 20:05:20.832Z | 10917 | user | voice | 52 | |
| 20:05:23.701Z | 10918 | assistant | | 104 | 5190 |
| 20:05:32.524Z | 10919 | user | voice | 45 | |
| **20:05:39.162Z** | **10920** | **assistant** | | **125** | **7610** |
| 20:06:15.753Z … 20:16:05.938Z | 10921–10934 | user | **overheard** | 14 of them | |

Each assistant turn immediately follows one of his `voice` turns —
10914←10913, 10916←10915, 10918←10917, 10920←10919. **Zero unprompted
utterances.** After **20:05:39.162Z** the robot spoke **0 times** through
20:34:42Z, while **14 `overheard` user turns** accumulated.

Its own bids in the same 1800 s:

| event | n | first | last |
|---|---|---|---|
| social.gaze_policy | 17 | 20:05:15.749Z | 20:12:59.686Z |
| social.openness | 4 | 20:05:55.732Z | 20:10:28.252Z |
| social.opening | 3 | 20:06:32.422Z | 20:10:32.870Z |
| social.initiate | 3 | 20:06:32.503Z | 20:10:32.971Z |
| social.l4 | 2 | 20:05:09.645Z | 20:10:09.792Z |
| social.addressing | 1 | 20:05:55.732Z | 20:05:55.732Z |
| agenda_collect | 1 | 20:10:08.263Z | 20:10:08.263Z |

The three `social.initiate` rows (denominator 3 of 3 in the window), read
20:13:45Z:

| ts | `$.kind` | `$.occasion` | `$.decided` | `$.held` | `$.skipped_answered` | `$.opening` chars | `$.rest_factor` |
|---|---|---|---|---|---|---|---|
| 20:06:32.503Z | occasion | op2848942 | 0 | 17 | 0 | 14 | 1.0 |
| 20:09:00.454Z | occasion | op2849338 | 0 | 17 | 0 | 14 | 1.0 |
| 20:10:32.971Z | occasion | op2849642 | 0 | 17 | 0 | 14 | 1.0 |

**A caveat on `decided`, because it is a name two surfaces spell.** The ROW's
`$.decided` reads 0 while `/health.social.decided` reads **1413** at
20:12:36Z — they are different quantities with the same name, and I make no
claim that `0` is a process total. The row's `$.held` (17) *does* equal
`/health.social.held` (17), and the row's `$.held` moved 0 → 17 between
20:02:18.945Z and 20:03:32.587Z (`measured here`, same-day series read
20:13:25Z), so the row's `$.held` is a process-cumulative counter. I report the
row field as the row field only.

**The silence from 20:05:39 is NOT attributable to the dismissal, and the rows
name a different cause.** `social.addressing` closed at **20:05:55.732Z** with
reason **`departure`** (step 2a), and `social.openness.$.why` in the window
reads:

| ts | openness | why |
|---|---|---|
| 20:05:55.732Z | available | **nobody_present** |
| 20:08:49.822Z | engaged | focus |
| 20:10:27.665Z | available | **nobody_present** |
| 20:10:28.252Z | engaged | focus |
| 20:13:56.826Z | available | below_edge |

No `withdrawn` in any of them. An effect's absence is not evidence about its
cause, and the cause the rows do carry is `departure` + `nobody_present`, not a
dismissal.

---

## Step 4 — the floor and the knob as the RUNNING child reads them

`measured here`, `curl -s --max-time 10 localhost:18792/health`, HTTP **200**,
27213 bytes, read **2026-10-23T20:12:36Z**, box clock `TZ=UTC`. Port 18792 is
`relayed` from the orchestrator as `brain/src/brain/app.py` `DEFAULT_PORT`. The
JSON was parsed with `python3 -I`, not grepped.

`/health.social.decision.questions.dismissal`, verbatim:

```json
{"asked": 2, "cleared": 0, "floor": 0.55, "max_top_p": 0.5124874971406915,
 "since_cleared": 2, "state": "asking"}
```

- **floor = 0.55**, from the running child, not from the brief.
- **`max_top_p` = 0.5124874971406915** is the same value as the "Be quiet." row's
  `$.p` (sqlite printed `0.512487497140692` at its default 15 significant
  digits; the JSON carries the 16th). **This joins the published counter to the
  ledger rows**: the health block's two asks are these two asks and no others.
- **asked = 2, cleared = 0, since_cleared = 2.** The floor has cleared **0
  times** on this process, and the store holds 2 of 2 asks all-time, so it has
  never cleared at all.
- **state = `asking`, not `inert`.** `INERT_AFTER = 64`
  (`brain/src/brain/decision/inert.py:55`) and `inert.py:171` returns
  `STATE_INERT` only at `since_cleared >= inert_after`; 2 < 64.

`/health.social.addressing`, same read:

```json
{"clock_read": true, "mode": "enforce", "open_for_s": 400.902, "opened_by": null,
 "overheard": 9, "spoke_at": null, "state": "closed", "token": null,
 "window_left_s": null}
```

Mode **`enforce`** from the running child, and `social.enabled: true`.

### The knobs, from the running child's environ

`measured here`, 2026-10-23T20:13:11Z. Read from **`/proc/4125514/environ`**,
the child with `comm=brain` — **not** MainPID 4125510, which is the `uv run`
wrapper. Read **one name per call** by a non-executing Python parser, and
**only the names are printed**; no value was echoed, and no file under
`~/.config/hexapod/` was opened, catted, sourced or grepped.

| knob | in the running child's environ |
|---|---|
| `BRAIN_GATE_DISMISSAL_MIN_P` | **ABSENT** |
| `BRAIN_GATE_ADDRESSING` | **ABSENT** |

Both knobs are absent, so **the live 0.55 is the declared default, not an
override**. The chain, re-read at citation time:
`turn/gates.py:554-557` reads `_float(get("BRAIN_GATE_DISMISSAL_MIN_P"), …)`
falling back to `_questions_mod().DEFAULT_MIN_P[DISMISSAL.kind]`, and
`brain/src/brain/decision/questions.py:238-246` declares that entry as
**0.55**, with its own comment recording where it came from: "0.55, FROM
gx10-1's HELD-OUT TWENTY, AND THE FLOOR IS NOT WHAT IS PROTECTING HIM … Of its
ten false friends, NINE are rejected by the acting set alone … Exactly one
reaches the floor at all, at top_p 0.4424. So the floor's own contribution to
the separation is 1 of 10 and the acting set's is 9 of 10."

That is the declared design, and the two rows in this window are consistent
with it: both were rejected by the acting set, and both also happen to sit
under the floor. `relayed` from the source comment; the 1-of-10 and 9-of-10
figures are 255's, not re-derived here.

`addressing_mode=_mode(get("BRAIN_GATE_ADDRESSING"), MODE_ENFORCE)`
(`turn/gates.py:551`), so the live `enforce` is also the code default.

---

## Step 5 — in plain words

**Did "Be quiet" close the conversation? No.** It was heard as a candidate and
the engine was asked about it — that part is deployed and it ran, 97 ms, on a
process that had been up since 15:50:05Z. The engine answered **`unclear`**
with a top probability of **0.5125**, and `unclear` is not an answer that can
silence the robot: the only answer that acts is `dismissal`, and it must also
clear **0.55**. This answer failed both tests. So nothing closed, nothing was
withdrawn, and the state stayed `open` — which is why `social.dismissal` holds
two rows with `withdrew` false, `social.addressing` has never once recorded a
close by `dismissal` in 268 transitions, and the withdrawal list was still
empty when I read it eight minutes later. The same thing had already happened
nine seconds earlier: "Not now, Reachy." was also a candidate, also answered
`unclear`, at 0.4668. On that turn the name clause ran first and re-opened the
conversation by name — but that ordering is not why it failed to close, because
the dismissal clause needs a confirmed answer and it did not have one; it would
have fallen through either way.

**Why did "Thank you" get an answer?** Because the conversation it arrived in
had never been closed. The gate judged it with the state already `open`, so it
took the `open` branch and was admitted as his turn — the gate row's `why` reads
`open`, and `turns` row 10915 was stored with `source='voice'`, not
`overheard`. It was not a roster failure: the roster read `fresh` on all five
turns in the window, so the fail-open `cannot_tell` path was not reached and
could not have been. The brief's expectation — that "Thank you" without the
name should be `overheard` after a close — is exactly right about the mechanism
and did not apply here, because there was no close for it to follow.

**One thing this read does not touch.** The robot answered the sentence that
told it to be quiet, with one word, and that is by design
(`_close(admit=True)`) and already an OPEN question to Ryan as RYAN-DECISIONS
105 — asked in `8f22b324`, not a finding of this read and not re-reported as a
defect. This read makes no ruling about whether any of this is harming his
experience and recommends no config change. It records what the rows say: the
logic is deployed, it was asked, and the engine's two answers were `unclear` at
0.4668 and 0.5125 against a floor of 0.55.

---

## What I could not measure — ABSENT, with the query

Each of these is ABSENT, not zero, and each is named with what was queried.

1. **A per-turn addressing `why` ROW.** None exists. `why` is not in
   `ADDRESSING_ROW_KEYS` (`rows.py:514-519`) and the two vocabularies are
   separated on purpose (`rows.py:487-491`). The `why` is readable only inside
   the gate row at `$.detail.addressing.why` and in the `$.trace` array
   (`turn/gates.py:2780,2790,2793`). I read it there. **The trap for the next
   reader: that row's `$.event` is NULL and its discriminator is `$.kind`
   (`'gate'`, 4662 of 4662), so a reader filtering on `$.event` finds nothing
   and would report the `why` as unrecorded.**
2. **`brain/src/brain/social/gates.py`** — does not exist (`ls
   brain/src/brain/social/`). The writer is `brain/src/brain/turn/gates.py`.
3. **`$.chosen` and `$.consumed`** — ABSENT paths, `typeof()` null on 2 of 2
   rows (query in step 1d). The writer spells them `verdict` and `withdrew`.
4. **`cannot_tell:*`, `closed`, `in_flight`** as gate `why` values — ABSENT, 0
   each over 4662 gate rows (query in step 2e, read 20:12:21Z). Three of the
   five declared words have never been written.
5. **`social.addressing.$.reason = 'dismissal'`** — ABSENT, 0 of 268 all-time
   (query in step 2a, read 20:14:20Z).
6. **`social.openness.$.why = 'withdrawn'`** — ABSENT, 0 of 2847 all-time
   (query in step 3a item 3, read 20:14:20Z).
7. **`social.floor_inert`** — ABSENT from the all-time `source='social'` event
   census (16 named buckets, step 1a). **This is BY DESIGN at this n and is not
   a silent instrument**, and I read the emit condition before saying so:
   `inert_rows` writes only what `WATCH.drain_newly_inert()` yields
   (`brain/src/brain/decision/inert.py:247-265`), the crossing needs
   `since_cleared >= inert_after` (`inert.py:155`), and `INERT_AFTER = 64`
   (`inert.py:55`) against `since_cleared = 2`. No row is owed. The live
   reading of the floor's inertness is `/health`'s `cleared: 0,
   since_cleared: 2, state: "asking"` instead.
8. **`$.opening`, `$.spoke`, `$.why` on `social.opening`** — ABSENT paths; see
   faults item a. That row's real keys are `detector`, `event`, `kind`,
   `strength`, `ts`, `who`, `window_s`.
9. **`brain.log`** — not read. The five steps were answerable from the store,
   `/health` and the source, and the log carries transcripts, so the cheapest
   correct move was not to open it.

### pytest: NOT RUN, and that is the clause

**No pytest was run for this brief — not `make test`, not a single file, not
even `--collect-only`.** The reason, recorded as the brief requires: 261 is a
read with no code change, so no test could pin anything, and a pytest process
in a worktree enters a concurrent receipt's `tools/box_census.sh` population as
a FOREIGN process and can VOID the other box's gate. Two receipts have already
been lost that way. Had one been genuinely required, it would have been
escalated rather than run, and `-m "not live"` would have been mandatory.

---

## My own faults, caught in this read

**a. I guessed three JSON paths on `social.opening` because a neighbouring
event carries them.** `social.initiate` does have `$.opening` (text) and
`$.why`, so I carried `$.opening`, `$.spoke` and `$.why` onto `social.opening`
and got NULL from all three on 5 rows that hold no such field. I caught it by
censusing that row's keys with `json_each(...).type` — real keys `detector`,
`event`, `kind`, `strength`, `ts`, `who`, `window_s` — and **did not publish
those NULLs as zeros**. Read the path at the writer; a key name taken from an
adjacent event is still a guess, and this one would have shipped "the robot
raised 3 openings and spoke on 0 of them" from a field that does not exist.

**b. I nearly reported an absent event as a dead instrument.** `social.floor_inert`
is missing from the all-time census, and my first reading of that was a silent
255 instrument. I read `inert_rows` and `INERT_AFTER` before writing anything:
at `since_cleared = 2` against a threshold of 64, **no row is owed**. An absent
row whose emit condition I have not read is not a finding.

**c. I left a malformed probe in a heredoc.** A leftover stub
(`... FROM ledger WHERE l_dummy IS NULL`) ran inside a multi-statement
`sqlite3` heredoc; it exited **1** with `Parse error near line 10: no such
column: l_dummy`. It failed loudly in its own call so no figure was taken from
it, but an earlier statement in that same heredoc had already printed — a
partially-executed script's output. I re-ran the intended query as its own call
rather than reading figures out of the half-run script. A multi-statement
heredoc makes the exit code one verdict over many statements; the fix is one
query per call when the exit matters.

**d. Two denominators over one population disagree by 3, and I did not
reconcile them.** The gate-row census read **4662** at 20:12:21Z and a plain
`COUNT(*)` of the same population read **4665** at 20:13:45Z. Likewise the
openness census classifies 2850 rows against a 2847-row figure taken four
minutes earlier. Nothing is wrong: **the store is LIVE and grew between the
reads.** Every denominator in this file is therefore stamped with the time it
was read, rather than being averaged, picked between, or quietly carried from
one section to another.

**e. My first reading of the clause order was wrong in direction.** I saw the
dismissal clause (line 398) sitting above `if state.open:` (line 409) and for a
moment took that to mean the dismissal clause runs first. It does not run
before the NAME clause at 375. I re-read the whole clause list by line number
(`grep -n` bounded to 355–460) before citing any of it, which is also what
turned up the more useful point in step 2f: the ordering was not what decided
this exchange.

**f. A relayed hash whose subject line does not say what it looks like it
says.** The brief's "253's dismissal is LIVE at `7c39eba1`" is correct, but
`7c39eba1`'s own subject is "252/251: four_gates tells no-docker from
no-container from stopped…", so it is the tree state at which the dismissal is
live, not 253's landing commit. I verified the thing that actually matters
(`git merge-base --is-ancestor 7c39eba1 HEAD` → exit 0) rather than quoting the
hash as a landing.

---

## Scratch and artefacts

Every query file and output is under
`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/b261-agent/`,
each with the marker line `AGENT b261` at the top so a concurrent agent's
output cannot be mistaken for this one: `01-census.txt`, `02-dismissal.txt`,
`03-addressing.txt`, `04-turnrows.txt`, `05-gatewaynull.txt`, `06-why.txt`,
`07-health.txt`, `08-environ.txt`, `09-bids.txt`, `10-three-turns.txt`,
`11-cumulative.txt`, `12-withdraw-absent.txt`, `13-absent-keys.txt`,
`14-deployed.txt`, `15-robot-spoke.txt`, `16-opening-keys.txt`, plus
`health-raw.json`. Nothing was written to `/tmp` directly and no generic
filename was used.
