# 276: the robot announced news it had already told him

Box gx10-1, 2026-10-24 (store read 19:0xZ to 19:23Z; `date -u` read in the same
call as the last query: **2026-10-24T19:23:18Z**). Brief
`docs/tasks/276-the-robot-announced-news-it-had-already-told-him.md`. Worktree
`/home/ryan/b276/wt`, detached at `dd27a560`, tree `2efb4ae9`, clean. Store
read-only throughout
(`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`), every query a
`SELECT`.

**`origin/main` ADVANCED to `f5131bb3` during this run** (gx10-1's other strand
landed 272's results, and the planning session landed a 273 amendment and the
275 brief). `dd27a560` is still an ancestor; the five incoming paths are
`docs/HANDOFF-PLANNING-SESSION.md`, `docs/architecture/personality.md`,
`docs/results/272-…`, `docs/tasks/273-…`, `docs/tasks/275-…` — **zero code
paths**, so every `file:line` below is unaffected, and the `personality.md`
move is row **2.1** (272's camera outage), not section 3. Checked with
`git diff --name-only dd27a560 origin/main`.

**Serves `docs/architecture/personality.md` section 3** (the one social decider
and what it is handed). **NO ROW MOVES**: the brief says a READ with no row
moves until a fix is briefed, and nothing here is a fix.

**pytest NOT RUN**, deliberately: this brief changes no code path, so there is
no arm to red. Nothing in this file was produced by a test. `make test`,
`test-orders`, `test-clock` and `four_gates.sh` were not run. No restart, no
knob, no turn sent to the robot's live session.

**THE STORE IS LIVE AND WAS BEING WRITTEN WHILE THIS FILE WAS MEASURED.** Two
all-time control counts taken four minutes apart differ (§4.1): both are
reported with the time they were read rather than reconciled.

---

## 0. THE ANSWER IN ONE LINE

**Neither of his two readings. The conversation history was complete and
current in every one of the 14 requests — including both 19:01 runs, which
carried the 18:59:04Z and 18:59:20Z turns verbatim (§1, exact set test, zero
discrepancies in either direction) — and the robot announced "exciting news"
because the speak-first frame at 19:01:21Z told it to say something else
entirely: a three-day-old note about an orca calf. It made a content-free
promise, and then, asked "What's that?", it answered the promise from the only
exciting thing in its context — the concert it had already told him about.**

His first reading is right about the *configuration* and wrong about the
*cause*: `thinking` is `false` on all 14 requests (§1.2). His second reading —
"the conversation history takes some time to be recomputed and included in the
context" — is **refuted exactly**: there is no recompute step on this path at
all (§3.1), and the measured lag is zero on all 14 requests (§1.1).

---

## 0.1 Citations

Every line quoted below was re-read from this worktree at the moment it was
written. Line numbers are in tree `2efb4ae9`; blob hashes are given because a
line number does not survive a move.

| path | blob at `2efb4ae9` |
| --- | --- |
| `brain/src/brain/context/history.py` | `4d6d152b77e180103e8b61ba1e4a8cbe5be3e07a` |
| `brain/src/brain/social/l4.py` | `68f61e7bba1a5b27c59260a0b1e20800c950a7d1` |
| `brain/src/brain/social/perform.py` | `095e5c2d8a4bee5295ab01c3ddca1866891a1ef6` |
| `brain/src/brain/social/submit.py` | `918ab2ac0f764a9271f82f29e50d3c7e17d09b6e` |
| `brain/src/brain/social/decide.py` | `9ff7ff7f5fa766a51a1400267862b76a4133d849` |
| `brain/src/brain/social/moment.py` | `ff0195ca9454ce768b82786a08b2e3c95a097ee1` |
| `brain/src/brain/turn/rows.py` | `4d5d3a2b5da2cbf79d1617617aaa8a650d9b85e2` |
| `mind/src/mind/agenda.py` | `6fde2b3038a10772552c1885885439631a845c9f` |
| `mind/src/mind/candidates.py` | `4d6b7491e688914d41e10f139afbcb368ed9e8d4` |
| `mind/src/mind/common.py` | `a51da0b447ac8bbb882bd6cb1ac1dcc22e6cc414` |

## 0.2 Three clocks, named once

- **CONSOLE stamps** are the brief's own times (18:58:30Z, 18:59:04Z,
  19:01:21Z, 19:01:25Z, 19:01:36Z, 19:01:48Z). Nothing in this file is measured
  from them.
- **`ledger.ts` / `turns.ts`** is the store's INSERT instant. Every figure
  below is from one of these two columns unless it says otherwise. Results
  267 §1.1 establishes that an assistant `turns.ts` is the run's TERMINAL,
  within about ±1 s of the reply's first PCM chunk — which is why the brief's
  console stamp 18:59:04Z and `turns.id=11008`'s `ts` 18:59:04.423Z agree.
- **A row's own internal `ts` key** is a third clock and differs from the
  column: `social.act` id 2922452 carries `"ts": "2026-10-24T19:01:20.941Z"`
  in its JSON while its `ledger.ts` column reads `19:01:25.404Z` — the
  decision's instant against the row's write. Both are quoted as themselves in
  §2 and neither is used as the other.

## 0.3 Producer census first

Every `source` in the store, all time, read 19:0xZ — the brief's "known
sources" list is a subset and does not name six of these:

| source | n | first | last |
| --- | --- | --- | --- |
| gateway | 1,722,394 | 2026-09-06T09:00:12.333Z | 2026-10-24T19:19:30.892Z |
| perception | 980,955 | 2026-09-11T23:56:34.817Z | 2026-10-24T19:19:36.813Z |
| model_gateway | 67,010 | 2026-09-06T07:14:44.937Z | 2026-10-24T19:18:20.741Z |
| social | 63,056 | 2026-10-02T05:49:51.148Z | 2026-10-24T19:15:11.746Z |
| scheduler | 42,297 | 2026-09-06T12:59:22.924Z | 2026-10-24T19:17:00.013Z |
| predict | 19,618 | 2026-09-07T05:05:36.657Z | 2026-10-24T19:15:11.802Z |
| memory | 9,868 | 2026-09-06T16:55:52.333Z | 2026-10-24T19:15:49.441Z |
| console | 3,990 | 2026-09-06T18:44:52.955Z | 2026-10-24T19:03:51.482Z |
| mood | 3,816 | 2026-09-06T22:50:27.897Z | 2026-10-24T19:15:11.654Z |
| route | 3,719 | 2026-09-06T23:18:39.088Z | 2026-10-24T19:02:12.995Z |
| appraiser | 3,306 | 2026-09-06T23:18:39.089Z | 2026-10-10T06:57:55.496Z |
| preoccupation | 1,766 | 2026-09-07T05:05:39.885Z | 2026-10-24T19:07:43.700Z |
| integration | 1,354 | 2026-09-06T15:55:51.130Z | 2026-10-24T18:30:14.919Z |
| intent | 878 | 2026-09-07T08:46:32.988Z | 2026-10-24T19:04:16.388Z |
| becoming | 222 | 2026-09-07T05:05:36.088Z | 2026-10-24T08:46:39.296Z |
| loom | 87 | 2026-09-07T05:05:38.467Z | 2026-10-24T08:45:01.142Z |
| reverie | 81 | 2026-09-07T05:05:39.463Z | 2026-10-24T08:45:01.553Z |
| belief | 45 | 2026-09-07T05:05:40.279Z | 2026-10-24T08:45:03.396Z |
| people | 45 | 2026-09-07T05:05:37.249Z | 2026-10-24T08:46:11.116Z |
| replay | 45 | 2026-09-07T05:05:39.703Z | 2026-10-24T08:45:02.058Z |
| rituals | 45 | 2026-09-07T05:05:37.842Z | 2026-10-24T08:46:11.912Z |
| episodic | 40 | 2026-09-07T09:37:58.846Z | 2026-10-24T08:46:38.867Z |
| soma | 33 | 2026-09-06T23:05:27.919Z | 2026-10-24T05:11:02.520Z |
| rhythm | 13 | 2026-10-19T16:29:36.151Z | 2026-10-23T21:29:52.134Z |

```sql
SELECT source, COUNT(*) n, MIN(ts) first, MAX(ts) last FROM ledger
GROUP BY source ORDER BY n DESC;
```

The discriminator on `source='gateway'` is `$.event`, established by a key
census and not assumed (`$.event` on 1,682 of the window's 1,689 gateway rows):

```sql
SELECT j.key, COUNT(*) n FROM ledger, json_each(ledger.json) j
WHERE ledger.source='gateway'
  AND ledger.ts >= '2026-10-24T18:50:00' AND ledger.ts < '2026-10-24T19:05:00'
GROUP BY j.key ORDER BY n DESC LIMIT 40;
```

The whole key list of a real `turn_request` row, with each member's type, taken
before any key was filtered on — `history_row_ids` is an `array`,
`history_run_ids` an `array`, `fold` an `object`, `thinking` the literal
`false`:

```sql
SELECT j.key, j.type FROM ledger, json_each(ledger.json) j
WHERE ledger.id = (SELECT MAX(id) FROM ledger WHERE source='gateway'
  AND json_extract(json,'$.event')='turn_request'
  AND ts >= '2026-10-24T18:50:00' AND ts < '2026-10-24T19:05:00')
ORDER BY j.key;
```

`fold`'s own keys, same method: `at_backstop`, `at_ceiling`, `boundary_seq`,
`dropped`, `last_row_id`, `layout`, `lines_words`, `max_blocks`,
`promises_cut`, `reseeds`, `scale`, `sealed_blocks`, `sealed_tokens`,
`summaries`, `summarised`, `summary_words`. **All four fields the brief names
exist under the names it used**; `summarised` and `summaries` are two different
keys and both are reported below.

---

## 1. Step 1: the one table, and the exact set test

### 1.1 Every run on `reachy` with a `turn_request` row, 18:58:00Z–19:02:00Z

**14 rows, not 17.** The brief's orchestrator counted 17 `turn_request` rows in
this window on `source='gateway'`; 3 of those are session **`reachy-iv`**, the
inner life, which the brief's step 1 scopes out ("every run on `reachy`"):

| session_id | n | MIN(ts) | MAX(ts) |
| --- | --- | --- | --- |
| `reachy` | 16 | 2026-10-24T18:58:12.296Z | 2026-10-24T19:04:00.411Z |
| `reachy-iv` | 3 | 2026-10-24T19:01:26.474Z | 2026-10-24T19:01:35.884Z |

(16 over the wider 18:50–19:05 cut; **14** inside 18:58:00–19:02:00.)

The table. `fold.summarised` and `fold.summaries` are both 0 on all 14 rows and
are collapsed into one column; `max_blocks` is the LIVE value off the row, not
the compiled default (§1.3):

| ledger_id | request ts (column) | run_id | req_idx | n history_row_ids | sealed_blocks | summarised / summaries | at_ceiling | promises_cut | max_blocks | thinking | tier | directive_chars |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2921651 | 18:58:12.296Z | `re7bef44d5814` | 1 | 4 | 0 | 0 / 0 | false | 0 | 8 | **false** | a | 0 |
| 2921665 | 18:58:14.641Z | `re7bef44d5814` | 2 | 4 | 0 | 0 / 0 | false | 0 | 8 | false | a | 0 |
| 2921734 | 18:58:30.964Z | `re168b9f51af7` | 1 | 6 | 0 | 0 / 0 | false | 0 | 8 | false | a | 0 |
| 2921805 | 18:58:40.492Z | `r86a7b409e2db` | 1 | 8 | 0 | 0 / 0 | false | 0 | 8 | false | a | 0 |
| 2921822 | 18:58:42.975Z | `r86a7b409e2db` | 2 | 8 | 0 | 0 / 0 | false | 0 | 8 | false | a | 0 |
| 2921887 | 18:58:53.942Z | `rae84c1765016` | 1 | 10 | 0 | 0 / 0 | false | 0 | 8 | false | a | 0 |
| 2921900 | 18:58:56.368Z | `rae84c1765016` | 2 | 10 | 0 | 0 / 0 | false | 0 | 8 | false | a | 0 |
| 2921930 | 18:59:00.819Z | `rae84c1765016` | 3 | 10 | 0 | 0 / 0 | false | 0 | 8 | false | a | 0 |
| 2921989 | 18:59:17.186Z | `r46c5ce057062` | 1 | 12 | 0 | 0 / 0 | false | 0 | 8 | false | a | 0 |
| 2922001 | 18:59:20.005Z | `r46c5ce057062` | 2 | 12 | 0 | 0 / 0 | false | 0 | 8 | false | a | 0 |
| **2922430** | **19:01:22.518Z** | **`rc96457fe3022`** | 1 | **14** | 0 | 0 / 0 | false | 0 | 8 | false | a | **942** |
| 2922521 | 19:01:36.361Z | `r310214a8bdc0` | 1 | **16** | 0 | 0 / 0 | false | 0 | 8 | false | a | 0 |
| 2922541 | 19:01:38.867Z | `r310214a8bdc0` | 2 | 16 | 0 | 0 / 0 | false | 0 | 8 | false | a | 0 |
| 2922579 | 19:01:44.723Z | `r310214a8bdc0` | 3 | 16 | 0 | 0 / 0 | false | 0 | 8 | false | a | 0 |

```sql
SELECT ledger.id, ledger.ts,
       json_extract(json,'$.run_id'), json_extract(json,'$.request_index'),
       json_array_length(json,'$.history_row_ids'),
       json_extract(json,'$.history_row_ids'),
       json_extract(json,'$.fold.sealed_blocks'),
       json_extract(json,'$.fold.summarised'),
       json_extract(json,'$.fold.summaries'),
       json_extract(json,'$.fold.at_ceiling'),
       json_extract(json,'$.fold.promises_cut'),
       json_extract(json,'$.fold.max_blocks'),
       json_extract(json,'$.thinking'), json_extract(json,'$.tier'),
       json_extract(json,'$.directive_chars')
FROM ledger
WHERE source='gateway' AND json_extract(json,'$.event')='turn_request'
  AND json_extract(json,'$.session_id')='reachy'
  AND ts >= '2026-10-24T18:58:00' AND ts < '2026-10-24T19:02:00'
ORDER BY ledger.ts;
```

### 1.2 The two turns, by id, and the exact membership test

The brief asks whether the 18:59:04Z and 18:59:20Z turns' row ids are PRESENT
in the 19:01:25Z and 19:01:48Z runs' lists. Those turns are, by id:

| turns.id | ts (column) | turn_seq | role | source | run_id | text |
| --- | --- | --- | --- | --- | --- | --- |
| **11008** | 2026-10-24T18:59:04.423Z | 9076 | assistant | — | `rae84c1765016` | "…**Barracuda, the Heart tribute band, plays tonight at the Winspear in Sidney.** [EMOTION:happy] That's the one you're heading to." |
| **11010** | 2026-10-24T18:59:20.996Z | 9078 | assistant | — | `r46c5ce057062` | "[EMOTION:thinking] [LOOK:ryan] Yeah, I've got it. [EMOTION:happy] **Barracuda at the Winspear, Sidney.**" |

The 19:01:25Z remark is run **`rc96457fe3022`** (its assistant turn is
`turns.id=11012`, ts 19:01:25.140Z) and the 19:01:48Z reply is run
**`r310214a8bdc0`** (`turns.id=11016`, ts 19:01:48.568Z). Their lists, printed
in full:

- `rc96457fe3022`, request at 19:01:22.518Z, 14 ids:
  `[10993, 10994, 10997, 10998, 11001, 11002, 11003, 11004, 11005, 11006,`
  **`11007, 11008, 11009, 11010`**`]` → **11008 PRESENT, 11010 PRESENT.**
- `r310214a8bdc0`, requests at 19:01:36.361Z / 19:01:38.867Z / 19:01:44.723Z,
  16 ids each: the 14 above plus `11011, 11012` →
  **11008 PRESENT, 11010 PRESENT, on all three requests.**

That is the brief's question answered as set membership rather than as a
threshold. The stronger form — **every** request's list against **every**
`reachy` turn that existed when it went out — is one query, and it comes back
exact on all 14:

| ledger_id | request ts | run_id | req_idx | n got | n expected | in got not expected | in expected not got | has 11008 | has 11010 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2921651 | 18:58:12.296Z | `re7bef44d5814` | 1 | 4 | 4 | 0 | 0 | 0 | 0 |
| 2921665 | 18:58:14.641Z | `re7bef44d5814` | 2 | 4 | 4 | 0 | 0 | 0 | 0 |
| 2921734 | 18:58:30.964Z | `re168b9f51af7` | 1 | 6 | 6 | 0 | 0 | 0 | 0 |
| 2921805 | 18:58:40.492Z | `r86a7b409e2db` | 1 | 8 | 8 | 0 | 0 | 0 | 0 |
| 2921822 | 18:58:42.975Z | `r86a7b409e2db` | 2 | 8 | 8 | 0 | 0 | 0 | 0 |
| 2921887 | 18:58:53.942Z | `rae84c1765016` | 1 | 10 | 10 | 0 | 0 | 0 | 0 |
| 2921900 | 18:58:56.368Z | `rae84c1765016` | 2 | 10 | 10 | 0 | 0 | 0 | 0 |
| 2921930 | 18:59:00.819Z | `rae84c1765016` | 3 | 10 | 10 | 0 | 0 | 0 | 0 |
| 2921989 | 18:59:17.186Z | `r46c5ce057062` | 1 | 12 | 12 | 0 | 0 | **1** | 0 |
| 2922001 | 18:59:20.005Z | `r46c5ce057062` | 2 | 12 | 12 | 0 | 0 | **1** | 0 |
| 2922430 | 19:01:22.518Z | `rc96457fe3022` | 1 | 14 | 14 | 0 | 0 | **1** | **1** |
| 2922521 | 19:01:36.361Z | `r310214a8bdc0` | 1 | 16 | 16 | 0 | 0 | **1** | **1** |
| 2922541 | 19:01:38.867Z | `r310214a8bdc0` | 2 | 16 | 16 | 0 | 0 | **1** | **1** |
| 2922579 | 19:01:44.723Z | `r310214a8bdc0` | 3 | 16 | 16 | 0 | 0 | **1** | **1** |

```sql
WITH req AS (
  SELECT ledger.id AS lid, ledger.ts AS lts,
         json_extract(ledger.json,'$.run_id') AS run_id,
         json_extract(ledger.json,'$.request_index') AS ri,
         ledger.json AS j
  FROM ledger
  WHERE ledger.source='gateway' AND json_extract(ledger.json,'$.event')='turn_request'
    AND json_extract(ledger.json,'$.session_id')='reachy'
    AND ledger.ts >= '2026-10-24T18:58:00' AND ledger.ts < '2026-10-24T19:02:00'
),
got AS (SELECT req.lid, CAST(j.value AS INTEGER) AS rid FROM req, json_each(req.j,'$.history_row_ids') j),
want AS (
  SELECT req.lid, t.id AS rid FROM req JOIN turns t
    ON t.session_id='reachy' AND t.id >= 10993 AND t.ts < req.lts
       AND COALESCE(t.run_id,'') <> COALESCE(req.run_id,'')
)
SELECT req.lid, req.lts, req.run_id, req.ri,
       (SELECT COUNT(*) FROM got WHERE got.lid=req.lid),
       (SELECT COUNT(*) FROM want WHERE want.lid=req.lid),
       (SELECT COUNT(*) FROM got WHERE got.lid=req.lid AND got.rid NOT IN (SELECT rid FROM want WHERE want.lid=req.lid)),
       (SELECT COUNT(*) FROM want WHERE want.lid=req.lid AND want.rid NOT IN (SELECT rid FROM got WHERE got.lid=req.lid)),
       (SELECT COUNT(*) FROM got WHERE got.lid=req.lid AND got.rid=11008),
       (SELECT COUNT(*) FROM got WHERE got.lid=req.lid AND got.rid=11010)
FROM req ORDER BY req.lts;
```

**The expectation's two bounds are stated because they are the only place this
test could be wrong.** `t.id >= 10993` is the first `reachy` turn after the
18:30:11.579Z boot (§4.2); `COALESCE(t.run_id,'') <> req.run_id` excludes the
request's own user turn, which is the live turn and not history. With those two
bounds the two sets are **identical on all 14 requests, zero in either
direction**. The denominator is 14 of 14 requests, 162 id-slots in all.

**So the measured lag from a turn's INSERT to its appearance in the next
request is zero turns.** `turns.id=11008` was inserted 18:59:04.423Z and was in
the next request, 18:59:17.186Z. `11010` was inserted 18:59:20.996Z and was in
the next request, 19:01:22.518Z. `11012` was inserted 19:01:25.140Z and was in
the next request, 19:01:36.361Z. **There is no request anywhere in the window
that was missing a turn that existed when it went out.**

### 1.3 `thinking` is off, and `max_blocks` is 8 and not 16

`thinking` is the JSON literal `false` on all 14 rows (`json_type` = `false`,
not a 0 that could be a missing key), `thinking_budget` is 21 on all 14, `tier`
is `a` on all 14, `tool_count` 20 on all 14. So his first reading is right that
the model is running **without thinking enabled**. It is not what produced this
behaviour: §1.2 shows the context was intact and §2 shows what the frame
actually asked for.

**`max_blocks` on the live rows is 8.** The brief's planning read says
`BRAIN_HISTORY_MAX_BLOCKS` is 16. `history.py:545` is
`DEFAULT_MAX_BLOCKS = 16` — that is the COMPILED default, and the running
brain's own rows say 8, so the knob is set below the default on this box. The
row is the instrument here (a knob's state is read from the running child, and
this child wrote it); `~/.config/hexapod/*` was not read, per the brief's
refusals.

**It did not matter, and the reason is worth more than the number.**
`at_ceiling` is `sealed_blocks >= self.max_blocks`
(`history.py:1438-1439`) — the ceiling is counted in SEALED blocks, and
`sealed_blocks` is **0** on all 14 rows. `sealed_tokens` 0, `summaries` 0,
`summarised` 0, `dropped` 0, `reseeds` 0, `promises_cut` 0 throughout.
`lines_words` grows monotonically 41 → 64 → 103 → 124 → 182 → 201 → **219**.
Two hundred and nineteen words. Nothing was folded, summarised, sealed or
dropped because there was nothing like enough to fold.

---

## 2. Step 2: the L4 words row, the `social.initiate` row, and the want

### 2.1 The rows, and the field names that are not where the brief expects

The brief asks the `social.initiate` row for "subject, origin, why, store_key,
the want's reason". **Three of those five are not keys on that row.** A key
census of all 104 `source='social'` rows in 18:50–19:05 finds `origin` (10
rows), `subject_chars` (9) and `why` (18) — and **no `store_key` key on any
social row at all**. `subject` as a key does not appear either; `subject_chars`
is the only thing written, by design — `len(subject or "")` at all six
`_record` sites in the words job (`l4.py:752, 766, 796, 800, 820, 827`) and
`len(str(decision.get("subject") or ""))` at `perform.py:425`. So the answer is
assembled from the three rows that do carry those fields, each named:

**`social.initiate`, ledger id 2922425, column ts 2026-10-24T19:01:20.940Z,
writer `brain.social.moment`:**

```json
{"event": "social.initiate", "ts": "2026-10-24T19:01:20.940Z",
 "occasion": "op2922424", "opening": "social.opening", "who": null,
 "skipped_answered": 0, "drained": {"agenda": 4, "curiosity": 16, "mull": 1},
 "drained_total": {"agenda": 4642, "curiosity": 21164, "mull": 1311, "rhythm": 0},
 "decided": 3, "refused": {}, "held": 143, "rest_factor": 1.0,
 "kind": "occasion", "why": null, "declined_since_last": null}
```

`why` is **null** here. The opening it names, `op2922424`, is
`social.opening` id 2922424, column ts 19:01:20.898Z: `kind`
`attentive_episode`, `strength` 0.836, `detector` `attentive_hold`,
`window_s` 5.0, `who` `id:Ryan`.

**`social.submit`, ledger id 2922427, column ts 19:01:21.064Z, writer
`brain.social.submit`** — this is the row that carries the want's identity:

```json
{"event": "social.submit", "delivered": true, "reason": "",
 "admission": "run_now", "run_id": "rc96457fe3022",
 "agenda_id": "loom:-:curiosity loom 1a160499ab2", "why": "act",
 "directive_chars": 198, "rest_factor": 1.0, "shut": []}
```

**`social.l4`, ledger id 2922449, column ts 19:01:25.404Z, writer
`brain.social.l4`** — the words row:

```json
{"event": "social.l4", "ts": 1792868480.941, "job": "words", "admitted": true,
 "reason": "", "cap": 6, "used": 1, "kind": "words", "rung": null,
 "call_ms": 4338, "tier": "a", "run_id": "rc96457fe3022", "opening": null,
 "who": null, "note_chars": 83, "subject_chars": 26, "origin": "loom",
 "want": ""}
```

And `social.act` from `brain.social.perform`, ledger id 2922452, column ts
19:01:25.404Z, internal `"ts": "2026-10-24T19:01:20.941Z"`: `kind` `remark`,
`rung` **4**, `why` `act`, `opening` `attentive_episode`, `delivered` true,
`openness` `engaged`, `f` 5.0, `parts` `["rc96457fe3022"]`, `subject_chars`
26, `origin` `loom`.

```sql
SELECT id, ts, writer, json FROM ledger
WHERE source='social' AND ts >= '2026-10-24T18:50:00' AND ts < '2026-10-24T19:05:00'
  AND json_extract(json,'$.event') IN
      ('social.l4','social.initiate','social.act','social.submit','social.opening')
ORDER BY ts;
```

So, as the brief asks them:

| the brief's field | value | the row and key it came from |
| --- | --- | --- |
| subject | `curiosity loom 1a160499ab2` (26 chars, the item's SLUG) | `social.l4`.`subject_chars` = 26, reconstructed exactly in §2.2 |
| origin | `loom` | `social.l4`.`origin`, `social.act`.`origin` |
| why | `act` | `social.submit`.`why`, `social.act`.`why`. **`social.initiate`.`why` is null** |
| store_key | `curiosity.loom-1a160499ab2` | **not on any social row**; from `state` (§2.3) and reconstructed in §2.2 |
| the want's reason | `""` — the EMPTY string, not `want_unresolved` | `social.l4`.`want` |

`want` is the field `l4.want_reason` writes (`l4.py:577-588`), and its two
values are `WANT_UNRESOLVED` = `"want_unresolved"` (`l4.py:528`) and `""`.
**`""` means the frame quoted a real note.** That is the structural
discriminator: `want_reason` returns `WANT_UNRESOLVED` exactly when
`keyed and not note` (`l4.py:586-587`), so `""` on a row whose `subject_chars`
is 26 — the length of a slug, not of prose — says a key WAS carried and a note
WAS resolved for it.

### 2.2 THE FRAME THE MODEL WAS GIVEN, RECONSTRUCTED AND PROVEN BY ITS HASH

`directive_chars` is spelled by **two different writers with two different
subjects**, and the two values on this one remark differ because of it:

- `brain/src/brain/social/submit.py:300` — `"directive_chars": len(DIRECTIVE)`
  → **198**, the FIXED directive that stands in the user position. That is the
  `social.submit` row's 198, and it is byte-for-byte the text of
  `turns.id=11011` (198 chars): *"(nothing was said to you — you are choosing
  to speak first. Say the one thing you have been meaning to say, in your own
  words, in a sentence or two. If it no longer seems worth saying, stay
  silent.)"*
- `brain/src/brain/turn/rows.py:679` — `"directive_chars": 0 if not directive
  else len(directive)` → **942**, which is the `words_frame` in the SYSTEM
  position. That is the `turn_request` row's 942.

The 942-char frame's text is not in the ledger: `rows.py:678` writes
`"directive": directive if (directive_is_ours and directive) else None` and the
row carries `null`, with only `directive_sha` = **`b1f46205e0cefb3a`**
(`rows.py:680`, `digest` = first 16 hex of sha256). So the frame was
**rebuilt from the writer and checked against that hash**, in this worktree:

```python
# PYTHONPATH over the four src dirs; UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv
import brain.social.l4 as l4
from brain.turn.rows import digest
note = ("The robot's desire to prioritize the orca calf news over the attack "
        "story reveals a preference for positive, tangible biological data "
        "over complex human tragedy.")
f = l4.words_frame(subject="curiosity loom 1a160499ab2", origin="loom",
                   why="act", note=note,
                   store_key="curiosity.loom-1a160499ab2")
assert l4.__file__ == "/home/ryan/b276/wt/brain/src/brain/social/l4.py"
len(f)        # -> 942            == the row's directive_chars
digest(f)     # -> b1f46205e0cefb3a  == the row's directive_sha
```

**Both match.** `len(f) == 942` and `digest(f) == "b1f46205e0cefb3a"`. The
inputs are not guesses: `subject` is 26 chars (`social.l4.subject_chars`),
`origin` is `loom` (`social.l4.origin`), `why` is `act`
(`social.submit.why`), and `note` is the `question` text of the one `state` row
whose key is the slug's key (§2.3). This is a **reconstruction confirmed
against the instrument that recorded the original**, not a plausible rebuild.

So this is what the robot was told to say at 19:01:21Z, verbatim, in the system
position:

> You are about to speak first, unprompted. Two answers other than words are
> open to you and both are real choices, not failures:
>   * reply exactly STAY_SILENT if saying anything now would be worse than
> saying nothing;
>   * reply exactly INSTEAD: \<n\> with n 0, 1, 2 or 3 if something smaller than a
> sentence fits better -- 0 a glance, 1 a glance with your antennas up, 2 a
> short sound, 3 a look that shows what you feel.
> Otherwise say the one thing you have been meaning to say, in a sentence or
> two, and nothing else.
>
> **The thing you have been meaning to say is this note of your own:**
>   **"The robot's desire to prioritize the orca calf news over the attack story
> reveals a preference for positive, tangible biological data over complex
> human tragedy."**
> **It reached your agenda from loom, and now is the moment for it (act).** It is
> your own note to yourself, not a quotation of anyone and not a script -- say
> what it is about, now, in your own words.

**The subject was not the concert. It was a three-day-old note about an orca
calf.** The robot's reply was *"[EMOTION:surprised] Hey, Ryan!
[EMOTION:excited] I have some exciting news for you!"* — 83 chars
(`note_chars: 83`, and `turns.id=11012`'s text is 83 chars), which mentions
neither the orca note nor the concert. It is a promise with no content in it.

The frame's two message slots, from the `turn_request`'s own
`messages` digest array: `[{role: system, chars: 60698}, {role: user, chars:
1020}]`. The 942-char frame rides in that 60,698-char system position, and the
219-word history region rides there too.

### 2.3 The row that CREATED the want: writer, ts, and which turn it came from

Two rows, same instant, **2026-10-21T21:06:40.512Z** — three days and 22 hours
before it was spoken:

| ledger id | ts (column) | writer | source | event |
| --- | --- | --- | --- | --- |
| 2551657 | 2026-10-21T21:06:40.512Z | `mind.residents` | `memory` | `note_curiosity` |
| 2551658 | 2026-10-21T21:06:40.512Z | `mind.loom` | `loom` | `reflective_pass` |

```json
{"event": "note_curiosity", "family": "memory", "run_id": null,
 "session_id": null, "key": "curiosity.loom-1a160499ab2",
 "question": "The robot's desire to prioritize the orca calf news over the attack story reveals a preference for positive, tangible biological data over complex human tragedy.",
 "origin": "loom", "ephemeral": false, "salience": 0.5}
```

```json
{"event": "reflective_pass", "family": "loom", "faculty": "loom",
 "ts": 1792616798.8984616, "at": "2026-10-21T21:06:38.898Z",
 "armed": "curiosity.loom-1a160499ab2", "arm_id": "loom-1a160499ab2",
 "realization": "The robot's desire to prioritize the orca calf news over the attack story reveals a preference for positive, tangible biological data over complex human tragedy.",
 "watch_terms": ["orca", "calf", "briefing", "attack"],
 "beat_ids": ["m2544173", "m2544168"], "why": "", "expired": 0}
```

**Which turn it came from, by key name.** `run_id` is **null** and
`session_id` is **null** on the creating row, and `beat_ids`
(`["m2544173", "m2544168"]`) are memory-beat ids, not turn ids. So the honest
answer is: **this want did not come from a turn.** It came from the loom's own
reflective pass over two memory beats — `mind.loom`'s `reflective_pass`,
`arm_id` `loom-1a160499ab2`, `at` 2026-10-21T21:06:38.898Z, i.e. 1.6 s before
the row was written. The `state` row the note lives in and the slug derives
from:

| key | writer | ts | updated_at | question |
| --- | --- | --- | --- | --- |
| `curiosity.loom-1a160499ab2` | `mind.residents` | 2026-10-21T21:06:40.512Z | 2026-10-24T19:20:12.478Z | (the orca sentence above) |

```sql
SELECT id, ts, writer, source, json_extract(json,'$.event') ev, json
FROM ledger WHERE json LIKE '%1a160499ab2%' ORDER BY id;

SELECT key, writer, ts, updated_at, json_extract(json,'$.question')
FROM state WHERE key='curiosity.loom-1a160499ab2';
```

The agenda id is `loom:-:curiosity loom 1a160499ab2`, which is
`Item.ident()` = `f"{origin}:{target}:{slug(subject)[:SUBJECT_CHARS]}"`
(`agenda.py:289-290`), with `-` standing for an untargeted item. The subject
slug is 26 characters — exactly `social.l4.subject_chars`.

---

## 3. Step 3: what retires or re-dates a want after a turn has spoken its subject

### 3.1 First, the thing that is NOT there — and it is the heart of his question

**Nothing anywhere asks whether the conversation already contains the want's
subject.** The want is selected, framed and spoken without any read of the
history region, and the two are assembled in different places: the want comes
through `moment.py:2886` → `perform.py:263-274` → `l4.words`
(`l4.py:734`, `words_frame`), and the history region comes through
`assembly.py:973` `refresh_history` → `history.py:1664` `per_turn_body`. The
only quantity that crosses is `subject_chars`, a length.

That is the third reading the brief allows, and it is the one the rows support.

### 3.2 What DOES exist: one mechanism, a same-local-day guard on the item's id

**Named, with its writers and its one reader.** It is not "none", and it is not
a retirement either.

- **The writer, twice.** `mind.agenda.mark_raised` (`agenda.py:495`) does
  `raised[ident] = local_date(now, tz)` (`agenda.py:505`) into
  `state.mind.agenda.raised`. Two production callers:
  `brain/social/perform.py:311` (`_mark_raised`, `perform.py:430`), gated on
  `spoke = said.get("admitted") is True and said.get("reason") == ""`
  (`perform.py:281`) — the SPEECH path, task 213's addition; and
  `brain/social/decide.py:369` — the DECLINE path.
  `_mark_raised` takes its ident from `decision.get("agenda_id")`
  (`perform.py:448-449`) and writes a ledger row only if the state save took
  (`perform.py:452-456`).
- **The one reader, in production.** `agenda.spent_today`
  (`agenda.py:469`, body `return raised_day(state, ident) == local_date(now,
  tz)` at `agenda.py:492`) is read at exactly **one** production site:
  `agenda.py:573`, inside `due` —
  `if not item.obligation and spent_today(state, ident, now=now, tz=tz): continue`
  — and `due` is called from `brain/social/moment.py:2886`. `tz` is
  `DEFAULT_TZ = "America/Vancouver"` (`mind/common.py:39`).
- **Also written, never read in production.** `agenda.once_per_day_per_person`
  (`agenda.py:510`) reads the same map, and has **zero** production call sites:
  its only callers are `tests/rules/test_agenda_raised_on_speech.py` and
  `tests/rules/test_mind_agenda.py`. `raised_day` (`agenda.py:455`) is called
  only from `spent_today`. The search, in full:

```bash
grep -rn "spent_today" --include=*.py .          # 3 non-test hits, all in agenda.py; one is agenda.py:573
grep -rn "once_per_day_per_person\|raised_day" --include=*.py . | grep -v /tests/
grep -rn '"raised"' --include=*.py . | grep -v /tests/   # the state map's only accessors
grep -rln "from mind import agenda\|from mind.agenda import\|import mind.agenda" --include=*.py . | grep -v /tests/
```

The last grep bounds the search: the only non-test files that can reach the
agenda API at all are `brain/mind_loop/inner_life.py`,
`brain/mind_loop/loop.py`, `brain/social/decide.py`, `brain/social/moment.py`,
`brain/social/perform.py` (plus `bench/139/simulate_hour_tick.py`), and the
`agenda.*` calls in them are: `due`, `load`, `to_candidate` (moment);
`load`, `mark_raised`, `save`, `log_lifecycle` (decide and perform). **Nothing
calls a retirement.** `drop_to_ceiling` and `sweep` are capacity and shelf
life, not retirement.

**I nearly published "no reader".** My first grep used the name `raised_today`,
which does not exist — the function was RENAMED to `spent_today` by task 213,
and its own docstring says so at `agenda.py:478-479`. On that spelling the
three predicates came back with zero production hits and the finding would have
been "a writer with no reader", which is false. The correct name has a reader
at `agenda.py:573` and the guard is live (§3.4). Recorded because the cure is
the rule: grep the names in the file, not the name in your head.

### 3.3 So the exact answer to step 3

**What retires a want once a turn has spoken its subject: NOTHING.** No
function removes the item, clears its key or marks it said.

**What re-dates it: `mark_raised`, and only by the CALENDAR DAY of the raise.**
The item is marked spent for the rest of the local day in
`America/Vancouver`, and becomes eligible again at local midnight, for the
whole of its shelf life. The mark is keyed on the item's `ident()` and knows
nothing about what was actually said: `spoke` is True whenever the run was
admitted and gave a reply (`perform.py:281`), whether or not the reply
mentioned the subject. **The 19:01:25 remark mentioned neither the orca note
nor anything else** — and it still spent the day, correctly by this rule.

### 3.4 The guard is live, and the shelf defeats it

The live map, read 19:2xZ:

| ident | day |
| --- | --- |
| `loom:-:curiosity loom 1a1602e2331` | 2026-10-24 |
| `loom:-:curiosity loom 1a1603bdf10` | 2026-10-24 |
| **`loom:-:curiosity loom 1a160499ab2`** | **2026-10-24** |
| `loom:-:curiosity loom 1a16313bcca` | 2026-10-24 |
| `reverie:-:curiosity reverie 1a16b353605` | 2026-10-23 |
| `reverie:-:curiosity reverie 1a16b4c1966` | 2026-10-23 |

```sql
SELECT j.key AS ident, j.value AS day FROM state, json_each(state.json,'$.raised') j
WHERE state.key='mind.agenda' ORDER BY j.value DESC, j.key;
```

So after 19:01:25 this want cannot be raised again until 2026-10-25 local. The
guard did fire.

**But the want has been raised SIX times on FOUR local days, and twice it beat
its own guard inside one day.** The `agenda.raised` ledger row keys on
`agenda_ref`, a 16-hex truncated sha256 of the ident
(`agenda.py:688-692`, `candidates.ref_for`), **not on the ident** — which is
why a `LIKE '%1a160499ab2%'` grep over the ledger returns the submits and not
the raises, and is a trap worth naming: `json_extract(json,'$.ident')` is NULL
on all 94 `agenda.raised` rows ever written, so a census on `$.ident` would
have classified nothing. The ref was verified, not assumed:
`ref_for("loom:-:curiosity loom 1a160499ab2")` → **`2b1ad7ab9b65e9ea`**, which
is the ref on the 19:01:25.404Z row.

This want's whole lifecycle, by that ref:

| ledger id | ts (column) | event |
| --- | --- | --- |
| 2552843 | 2026-10-21T21:13:17.435Z | `agenda.created` |
| 2556237 | 2026-10-21T21:29:48.657Z | `agenda.raised` |
| 2674332 | 2026-10-22T17:00:26.522Z | `agenda.raised` |
| 2716662 | 2026-10-22T21:14:04.109Z | **`agenda.expired`** |
| 2717343 | 2026-10-22T21:19:16.528Z | `agenda.raised` |
| 2802225 | 2026-10-23T15:31:22.758Z | `agenda.raised` |
| 2861990 | 2026-10-23T21:19:51.129Z | **`agenda.expired`** |
| 2866644 | 2026-10-23T21:44:37.061Z | `agenda.raised` |
| 2922451 | 2026-10-24T19:01:25.404Z | `agenda.raised` |

```sql
SELECT id, ts, json_extract(json,'$.event') ev, json_extract(json,'$.origin')
FROM ledger WHERE json_extract(json,'$.agenda_ref')='2b1ad7ab9b65e9ea' ORDER BY ts;
```

**Both same-local-day repeats are 5 and 25 minutes after an `agenda.expired`
row for the same ref**, and the mechanism is exact: `loom`'s shelf life is
`DAY_S` (`agenda.py:110`), `sweep` drops the expired item and then
**drops its entry from the `raised` map with it** (`agenda.py:446-448`,
"the decline marks of items that are gone go with them"), `collect` re-asks
every faculty on each pass, and the loom offers the same subject again — so the
want returns with its day unspent, the same day. The 10-22 pair is 10:00 and
14:19 local; the 10-23 pair is 08:31 and 14:44 local. **The denominator:** this
want is 1 of the 9 refs in the store with 4 or more raises, out of 94
`agenda.raised` rows all time (2026-10-17T19:20:49.140Z to
2026-10-24T19:01:25.404Z); six loom refs have 6 or 7 raises each.

Seven `social.submit` rows carry this agenda id (the sixth, 2026-10-23T15:27:10.365Z,
is `delivered: false`, `reason: "speaking"`), against six raises — the one
undelivered submit never spent a day, which is the gate behaving.

---

## 4. Step 4: the fold rows, and the boot

### 4.1 `history_fold` DOES NOT EXIST, and the real names

The brief asks for `history_fold` / `history_reseed` rows. **`history_fold` is
not an event this repo has ever written**: `grep -rn "history_fold"` over
`.py` finds only `BRAIN_HISTORY_FOLD_SILENCE_S` /
`BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS` knob names in `app.py:1316-1324,
1518-1524` and two constants, no row. The two events the history module writes
are set at `history.py:1032` (`record["event"] = "history_reseed"`) and
`history.py:1062` (`record["event"] = "history_summary"`), both under
`source='gateway'`, writer `brain.context.history`.

`history_reseed` and `history_summary` also appear in `row_keys.py:2395` — but
that list is **`HEALTH_WRITES`, the `/health` route's top-level keys**, not a
source list. Reading it as sources is how the name gets looked for in the wrong
column.

**The absence, with its denominator, its bound and its writer.** Writer:
`brain.context.history`, `source='gateway'`.

| cut | n |
| --- | --- |
| `history_reseed`, `reachy`, boot 18:30:11.579Z → 19:02:00Z | **0** |
| `history_reseed`, `reachy`, 2026-10-24 whole UTC day | 19 |
| `history_reseed`, `reachy`, all time (control) | 3,301 |
| `history_reseed`, all sessions, all time (control) | 3,893 |
| `history_summary`, `reachy`, boot → 19:02:00Z | **0** |
| `history_summary`, all sessions, all time (control) | 388 |
| event `history_fold`, all time, any source | **0** |

```sql
SELECT COUNT(*) FROM ledger
WHERE json_extract(json,'$.event')='history_reseed'
  AND json_extract(json,'$.session_id')='reachy'
  AND ts >= '2026-10-24T18:30:11' AND ts < '2026-10-24T19:02:00';
-- plus the same with the bounds removed, and with 'history_summary'/'history_fold'
```

The all-sessions all-time `history_reseed` control read **3,891** at the first
query and **3,893** four minutes later: the brain is live and writing. Both
figures are measured here; neither is reconciled.

The last `history_reseed` on `reachy` before the window is **ledger id 2914741,
2026-10-24T09:28:37.393Z**, `blocks_before` 0 → `blocks_after` 2 — nine and a
half hours before Ryan spoke, and two boots earlier. **Zero reseeds and zero
summaries on `reachy` between the boot and 19:02Z**, which is consistent with
`sealed_blocks: 0` on all 14 requests and is the same fact read from the other
side.

### 4.2 The boot is 18:30:11.579Z, not 18:2x

Established rather than assumed:

| event | n | first | last |
| --- | --- | --- | --- |
| `brain_started` | **1** | **2026-10-24T18:30:11.579Z** | 2026-10-24T18:30:11.579Z |
| `engine_boot_verified` | 19 | 2026-10-24T18:30:12.928Z | 2026-10-24T19:04:38.619Z |

```sql
SELECT json_extract(json,'$.event') ev, COUNT(*) n, MIN(ts), MAX(ts) FROM ledger
WHERE source='gateway' AND ts >= '2026-10-24T17:00:00' AND ts < '2026-10-24T19:05:00'
  AND json_extract(json,'$.event') IN
      ('brain_started','engine_boot_verified','tick_started','tick_stopped','brain_stopped','boot_probes')
GROUP BY ev ORDER BY MIN(ts);
```

One `brain_started`, pid 57572, at **18:30:11.579Z**. The first `reachy` turn
of the region, `turns.id=10993`, is 18:30:17.040Z — 5.5 s later, *"[camera-presence]
Ryan just arrived."* That is why `turns.id` 10991/10992 (07:32Z) are in no
request's list and why the §1.2 expectation is bounded at `id >= 10993`: this
process's region starts at its own boot.

### 4.3 The region's state at 19:01:25Z, from the row that carries it

The `fold` object on the request that produced the 19:01:25Z speech
(ledger id 2922430, 19:01:22.518Z) — the brief asks for the region's state if a
row carries it, and this one does, in full:

```json
{"at_backstop": false, "at_ceiling": false, "boundary_seq": 10992,
 "dropped": 0, "last_row_id": 11011, "layout": "per_turn", "lines_words": 201,
 "max_blocks": 8, "promises_cut": 0, "reseeds": 0, "scale": 1.0,
 "sealed_blocks": 0, "sealed_tokens": 0, "summaries": 0, "summarised": 0,
 "summary_words": 0}
```

`layout: per_turn` (= `DEFAULT_LAYOUT`, `history.py:318`), `sealed_blocks: 0`,
so `per_turn_body` took its first branch — `if not self._sealed_text: return
self.lines_text()` (`history.py:1671-1672`) — and the prompt carried the
**whole region as plain lines, 201 words**, with nothing sealed, summarised,
dropped or cut. `last_row_id: 11011` is the current run's own user turn, which
is in the region and correctly absent from `history_row_ids`.

### 4.4 Out of scope, recorded because it is in the window

All 19 `engine_boot_verified` rows between 18:30:12.928Z and 19:04:38.619Z
carry `"status": "unavailable"`, `"unavailable_reason": "ValueError: boot
identity unavailable"`, `boot_repo`/`boot_snapshot`/`boot_block`/`container_id`
all null, every two minutes, all on pid 57572. That is a re-attempt loop that
never resolves. It has nothing to do with conversation context and no fix is
briefed here; it is written down so it is not re-found.

---

## 5. Step 5: which of his readings the rows support

**ONE SENTENCE, as the brief asks:** the rows support **neither** of his two
readings but the **third** — the history was complete and verbatim in every one
of the 14 requests (14/14 exact set matches, both the 18:59:04Z and 18:59:20Z
turn rows present in both 19:01 runs), so nothing was being recomputed and
nothing was missing, and the robot announced news it had already given because
the speak-first frame at 19:01:21Z handed it a *different* subject — a
three-day-old orca note — which it answered with a contentless promise, and
then, asked "What's that?", had to fill that promise from the only exciting
thing in its context: the concert.

### 5.1 The sequence, as the rows have it

1. **18:59:04.423Z**, `turns.id=11008`, run `rae84c1765016`: the robot searches
   (`tool_calls.id=952`, 18:59:00.703Z, `web_search`, *"Heart tribute concert
   Vancouver October 2026 Heart Foundation"*, 1,178 ms) and tells him Barracuda
   plays the Winspear.
2. **18:59:20.996Z**, `turns.id=11010`: *"Yeah, I've got it. Barracuda at the
   Winspear, Sidney."*
3. **19:01:20.898Z**: an `attentive_episode` opening, strength 0.836, who
   `id:Ryan`. `social.initiate` 19:01:20.940Z decides 3 of 143 held wants; the
   agenda drains 4 candidates.
4. **19:01:21.064Z**: `social.submit` delivers want
   `loom:-:curiosity loom 1a160499ab2` — the ORCA note — to run
   `rc96457fe3022` at rung 4.
5. **19:01:22.518Z**: the `turn_request` goes out with the **942-char frame**
   quoting the orca note (sha `b1f46205e0cefb3a`, reconstructed §2.2) and
   **14 history row ids including 11008 and 11010**.
6. **19:01:25.140Z**, `turns.id=11012`: *"Hey, Ryan! I have some exciting news
   for you!"* — 83 chars, no orca, no concert. `social.l4` `kind: words`,
   `want: ""`, `call_ms: 4338`. The item's day is spent
   (`agenda.raised`, 19:01:25.404Z).
7. **19:01:36.244Z**, `turns.id=11015`: *"What's that?"* The request at
   19:01:36.361Z has **16 history ids**, still both 11008 and 11010, and
   **`directive_chars: 0` — no want at all.** The model is holding its own
   promise of exciting news, the full record of having already said the
   concert, and no subject.
8. **19:01:44.608Z**: it searches again (`tool_calls.id=955`, `web_search`,
   *"Barracuda Heart tribute band Winspear Sidney BC October 24 2026"*,
   1,968 ms).
9. **19:01:48.568Z**, `turns.id=11016`: *"I went and looked it up while you
   were getting settled. Barracuda's playing the Winspear tonight, the Heart
   tribute… Mary Winspear Centre in Sidney, seven thirty…"*

```sql
SELECT id, ts, run_id, name, ms, arguments, length(result) FROM tool_calls
WHERE run_id IN ('rae84c1765016','r46c5ce057062','rc96457fe3022','r310214a8bdc0')
ORDER BY id;

SELECT id, ts, session_id, turn_seq, role, source, run_id, spoken_ms, text
FROM turns WHERE id BETWEEN 10990 AND 11016 ORDER BY id;
```

The remark run `rc96457fe3022` made **no** tool call. The second search is the
model answering for a claim it had already made.

### 5.2 What this is NOT, so the next reader does not re-run it

- **Not a recompute lag.** There is no recompute on this path.
  `per_turn_body` (`history.py:1664-1674`) returns the sealed text plus
  whatever has been appended since, and with `sealed_blocks: 0` it returned
  `lines_text()` outright. `drop_to_ceiling` (`history.py:1692`) is "the only
  place anything leaves the region" and `dropped` is 0 on all 14 rows.
- **Not the 8-block ceiling.** `at_ceiling` counts SEALED blocks
  (`history.py:1439`) and `sealed_blocks` was 0 throughout. The region was
  201–219 words.
- **Not thinking.** `thinking: false` on all 14 (§1.3) — true of the
  configuration, but the context was intact, so it is not an explanation of
  "does not keep conversation context".
- **Not the brief's own hypothesis, quite.** The brief reads it as "the
  frame's 'say this' outranked the history's 'already said'". The frame's "say
  this" was **not** the concert, so there was no contest between the frame and
  the history on that subject at all. What the frame did was prompt a *promise
  of news* that the robot could not keep from the orca note, and the history is
  then what it reached into — correctly, as the freshest exciting thing there.
  The brief's hypothesis has the right mechanism (the frame outranks) pointed
  at the wrong subject.

### 5.3 The state that would change these numbers

Named, as the house rule requires, without proposing a fix:

- A `turn_request` on `reachy` whose `history_row_ids` is a strict subset of
  the `reachy` turns that existed when it went out (the §1.2 query returning a
  non-zero `in_want_not_got`) would be evidence for his second reading. It
  has never happened in this window; the query is written to be re-run over
  any other.
- `sealed_blocks` reaching 8 on `reachy` would make `at_ceiling` true and
  `drop_to_ceiling` start shedding the oldest block — that is the first point
  at which "does not keep conversation context" would become literally true,
  and it is nowhere near.
- An `agenda.raised` row for a ref whose want's subject appears verbatim in the
  region at the moment of the raise would be the measurable form of "it said a
  thing it had already said". Nothing writes or reads such a comparison today
  (§3.1), so there is no such row to count.

---

## 6. Gates

**`tools/record_check.py`, the way `make lint` invokes it** (`Makefile:176`,
no arguments): **exit 0**, `record-check: clean`. It has nothing to say about
this file landing without a row move.

**ITS FIRST RUN WAS A VERDICT ABOUT A SUBJECT THAT WAS NOT THERE.**
`record_check`'s population is `git ls-files` (`record_check.py:17-18, 125,
313`), and this file was untracked, so the first run — `86 results file(s)
numbered 176+`, clean, exit 0 — had never read it. The file was then
`git add`ed (that one path only, no commit), re-run, and the denominator moved
by exactly one: **`87 results file(s) numbered 176+`, clean, exit 0**. That is
the run the verdict comes from. The path was unstaged again afterwards.

**`tools/union_check.py`** takes `<base> <head>` and is NOT part of `make lint`
— it is `make lint`'s companion in `tools/push_gate.sh:117`
(`PYTHONPATH= python3 tools/union_check.py "$1" "$2"`), run as its own call
with its exit read on the next line. Both runs:

- The push-gate invocation on this tree's real span,
  `merge-base HEAD origin/main` (= `dd27a560`) `.. HEAD`: `incoming paths
  (0)`, `scanned 416 tracked files under tests/ and tools/`,
  `READ DEPENDENCIES (0)`, **exit 0**. **That exit is about an empty incoming
  set**, because nothing is committed here; it is not a verdict about this
  file, and `union_check` cannot classify an uncommitted path at all.
- **Positive control**, so the 0 above is not read as a pass: `dd27a560
  origin/main`, a real non-empty docs-only set — `incoming paths (5)` listed,
  416 files scanned, `READ DEPENDENCIES (0)`, **exit 0**, the narrow route.
  The tool runs and discriminates.

No code was changed, no test was run, no row was moved in `personality.md`,
nothing was committed and nothing was pushed.
