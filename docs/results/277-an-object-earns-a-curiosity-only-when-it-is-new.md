# 277: an object earns a curiosity only when it is new

Brief `docs/tasks/277-an-object-earns-a-curiosity-only-when-it-is-new.md`,
including both amendments of 2026-10-24 (19:45Z, the census runs on gx10-1;
19:47Z, "THE MEMORY LIVES WHERE THE EDGE LIVES", which reshaped step 0's
distribution from a tracker gap to a ROOM gap). **Serves
`docs/architecture/personality.md` section 6** (6.2 Curiosity); rows 3.5 and
6.2 move with gx10-2's landing, not with this section.

**gx10-1 owns the `## Step 0 (gx10-1)` section below and nothing else in this
file. gx10-2 owns the rest** (the bound and its derivation, steps 1-4, the
suite count, the row moves).

Box gx10-1, worktree `/home/ryan/b276/wt`, detached at `6983c458`, tree
`eeee24c0`, clean. `origin/main` advanced to `1a564b7b` during this run (the
19:47Z amendment, `docs/CURRENT.md`, the handoff, and the 279 brief and its
research note — **zero code paths**, checked with
`git diff --name-only HEAD origin/main`, so every `file:line` below is
unaffected); `6983c458` is still an ancestor. Store read-only throughout
(`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`), every query a
`SELECT`. No test was run and no code was changed: this section is a read.

## Step 0 (gx10-1)

**Read window.** Every ledger figure in this section is bounded at
`ts < '2026-10-24T19:50:00Z'` so it is re-runnable; the store is live and was
still being written during the read (`object.enter`'s max `ts` moved six rows
between two calls). `date -u` in the same call as the last query:
**2026-10-24T19:59:09Z**. "Last seven days" is
`ts >= '2026-10-17T19:50:00Z'`, an ISO string compare, never a date function
on the column. All quantiles are **nearest-rank** on the ascending sample:
`idx = ceil(p/100 * n) - 1`, so every quantile is an observed value, and `n`
is printed beside each.

**Provenance labels used below**: *measured here* = this box, this read.
Nothing in this section is relayed or agent-measured.

---

### 0.0 THE ONE NUMBER gx10-2 IS BLOCKED ON

**The ROOM gap — a label leaving the room payload and returning to it —
all-time p50 = 188.0 s, n = 1,037 (8 distinct labels, 42 days).** Measured
here. The full quantile ladder, the seven-day figure (p50 = 640.8 s, n = 84)
and the counts below candidate bounds are in 0.3. The source is named in
0.3.1: it is **not** the room payload's own history, which does not exist in
the store, but the `object.enter` / `object.leave` ledger event pair folded
per LABEL, which is the room payload's membership rule written out.

**And the finding that should decide what the bound is FOR**: 22 of the 25
`curiosity.view.object.*` arms are for labels whose room presence has **one
interval and no gap at all** — they have never once left the room payload —
and those 22 arms hold **5,012 of the 5,020 arming events** (99.84%). A room
bound of any size, even one second, retires 99.84% of the object-curiosity
traffic, because that traffic is not about objects arriving: it is about
tracker keys being re-minted for furniture that never went anywhere. See 0.4.

---

### 0.1 Deliverable 1: the before-table

**SNAPSHOT, not cumulative, for the row and key counts.** `state` keeps no
history: it is overwritten per key, a swept key is simply gone, and these
counts are what exists at **2026-10-24T19:59:09Z**. `times` is cumulative *on
a surviving key* and survives a rewrite; a deleted key's `times` does not, so
`SUM(times)` is a lower bound on all arming ever done. The cumulative
companion that does survive is the `note_curiosity` LEDGER row (0.1.2), and
the two agree.

```sql
-- the before-table, one call (run 2026-10-24T19:59:09Z)
SELECT 'view.object',      COUNT(*), SUM(json_extract(json,'$.times')),
       COUNT(DISTINCT json_extract(json,'$.topic'))
  FROM state WHERE key LIKE 'curiosity.view.object.%'
UNION ALL
SELECT 'view.activity',    COUNT(*), SUM(json_extract(json,'$.times')),
       COUNT(DISTINCT json_extract(json,'$.topic'))
  FROM state WHERE key LIKE 'curiosity.view.activity.%'
UNION ALL
SELECT 'other curiosity.', COUNT(*), SUM(json_extract(json,'$.times')),
       COUNT(DISTINCT json_extract(json,'$.topic'))
  FROM state WHERE key LIKE 'curiosity.%' AND key NOT LIKE 'curiosity.view.%';
```

| prefix | keys (snapshot) | SUM(`times`) | distinct labels |
|---|---|---|---|
| `curiosity.view.object.%` | **25** of 354 `curiosity.%` | **5,020** | **25** |
| `curiosity.view.activity.%` | **7** of 354 | **931** | **7** |
| other `curiosity.%` (the denominator) | **322** of 354 | 1,330 | 98 |

- The three buckets partition `curiosity.%` exactly: 25 + 7 + 322 = 354, and
  `curiosity.view.%` that is neither object nor activity is **0 of 354**.
  **This confirms the three figures handed to me (25 / 7 / 322) unchanged.**
- The view arms are **32 of 354 curiosity keys (9.0%)** but **5,951 of 7,281
  `times` (81.7%)**. Read as a share of all curiosity, the two view arms are
  a tenth of the keys and four fifths of the traffic.
- **`times` is ABSENT on 144 of the 322 other rows** (`typeof(json_extract(
  json,'$.times'))` = `null`), so the 1,330 is a sum over **178 of 322** rows
  and not over the bucket. All 32 view rows carry it as `integer`. A sum
  stated over 322 would have been a figure over a population whose larger
  half has no such field.
- The field names were taken from the rows, not guessed:
  `SELECT json_each.key, json_each.type, COUNT(*) FROM state,
  json_each(state.json) WHERE state.key LIKE 'curiosity.view.object.%'
  GROUP BY 1,2` gives 18 keys on all 25 rows. **The label is a real field,
  `topic`** (`text`, 25 of 25, e.g. `action_figure`), not only the key's slug;
  the slug is the label with `[^a-z0-9]+` collapsed to `-`
  (`curiosity.view.object.action-figure` ↔ `action_figure`), so both are
  available and they agree 25 of 25.
- **There is no `label` field and no `since_last_seen_s` anywhere on these
  rows**; `trigger` is an object holding `{verbs, classes, person,
  refractory_s}` with `classes = [label]` and `refractory_s = 100.0`.

#### 0.1.1 The rows themselves (step 4's "existing rows are LISTED")

`curiosity.view.object.*`, by `times` descending, snapshot
2026-10-24T19:59:09Z. The **intervals** and **room gaps** columns are from
0.3 and are the whole argument of this brief.

| key | topic | times | status | room intervals | room gaps |
|---|---|---|---|---|---|
| `curiosity.view.object.glasses` | glasses | 1,931 | archived | 1 | **0** |
| `…headphones` | headphones | 601 | archived | 1 | **0** |
| `…toy-airplane` | toy_airplane | 428 | archived | 1 | **0** |
| `…bottle` | bottle | 409 | archived | 1 | **0** |
| `…shelf` | shelf | 396 | archived | 1 | **0** |
| `…figurine` | figurine | 253 | archived | 1 | **0** |
| `…microphone-stand` | microphone_stand | 221 | archived | 1 | **0** |
| `…armchair` | armchair | 194 | archived | 1 | **0** |
| `…poster` | poster | 147 | archived | 1 | **0** |
| `…desk` | desk | 75 | resolved | 1 | **0** |
| `…screen` | screen | 71 | resolved | 1 | **0** |
| `…book` | book | 56 | archived | 1 | **0** |
| `…keyboard` | keyboard | 50 | resolved | 1 | **0** |
| `…mouse` | mouse | 49 | archived | 1 | **0** |
| `…lamp` | lamp | 34 | archived | 1 | **0** |
| `…lamp-head` | lamp_head | 31 | resolved | 1 | **0** |
| `…lamp-base` | lamp_base | 20 | archived | 1 | **0** |
| `…action-figure` | action_figure | 17 | archived | 1 | **0** |
| `…lamp-arm` | lamp_arm | 13 | open | 1 | **0** |
| `…vinyl-record` | vinyl_record | 10 | archived | 1 | **0** |
| `…pen` | pen | 4 | archived | **733** | **672** |
| `…microphone` | microphone | 4 | archived | 1 | **0** |
| `…helmet` | helmet | 2 | resolved | **25** | **8** |
| `…lamp-shade` | lamp_shade | 2 | archived | 1 | **0** |
| `…closet` | closet | 2 | open | **30** | **14** |

Status: 18 archived, 5 resolved, 2 open, of 25.

`curiosity.view.activity.*`, all 7: `idle` 451, `desk` 332, `unknown` 114,
`eating` 28, `talking` 3, `resting` 2, `moving` 1 — **all 7 archived**, sum
931. Note `unknown` 114: the gist's enum includes a value meaning "could not
tell", and an activity *change* into or out of it armed a curiosity 114 times.

`origin` on all 32 view rows is **`brain.social.moment`** — the writing
FACULTY, not a kind. **A note for gx10-2's step 2**, which asks for
`origin='view'` on the arm: `origin` is already occupied by the faculty name
(`_note_view` passes `faculty=WRITER`, `moment.py:1548`, with `WRITER =
"brain.social.moment"` at `moment.py:78`, and
`residents.arm_curiosity` writes it to `origin` both on the `state` row and
on the `note_curiosity` ledger row, `residents.py:517`). Writing `'view'`
there would erase which faculty armed the row for every reader, including the
`note_curiosity` census in 0.1.2. A second field, or the `trigger` dict, is
the place for the glance/thought axis; gx10-2 owns that call.

#### 0.1.2 The cumulative control: `note_curiosity` ledger rows

`state` is destructive, so the before-table's baseline for step 4 is checked
against the ledger, which is never pruned. `residents.arm_curiosity` appends
one `note_curiosity` row per call (`residents.py:507-520`).

```sql
SELECT CASE
  WHEN json_extract(json,'$.key') LIKE 'curiosity.view.object.%'   THEN 'view.object'
  WHEN json_extract(json,'$.key') LIKE 'curiosity.view.activity.%' THEN 'view.activity'
  WHEN json_extract(json,'$.key') LIKE 'curiosity.%'               THEN 'other curiosity.'
  ELSE 'NOT a curiosity. key' END AS bucket,
  COUNT(*) AS rows, COUNT(DISTINCT json_extract(json,'$.key')) AS keys,
  MIN(ts), MAX(ts)
FROM ledger
WHERE json_extract(json,'$.event')='note_curiosity' AND ts < '2026-10-24T19:50:00Z'
GROUP BY 1 ORDER BY 2 DESC;
```

| bucket | rows (CUMULATIVE) | distinct keys | first | last |
|---|---|---|---|---|
| view.object | **5,007** | 25 | 2026-10-12T22:56:51.240Z | 2026-10-24T19:46:33.747Z |
| other `curiosity.` | 1,330 | 178 | 2026-09-06T16:04:15.780Z | 2026-10-24T19:37:44.032Z |
| view.activity | **931** | 7 | 2026-10-12T22:58:46.412Z | 2026-10-24T19:33:20.019Z |

The fourth bucket, "NOT a `curiosity.` key", is **0 rows** — every
`note_curiosity` row names a `curiosity.` key, so nothing is misclassified
into a silent remainder. Total 7,268. The ledger and the snapshot agree
exactly on view.activity (931 = 931) and on other (1,330 = 1,330), and
differ by 6 and 7 on view.object (5,007 bounded at 19:50:00Z against 5,020
read at 19:59:09Z) — the live writer, not a discrepancy: `glasses`'s
`last_seen` is 19:53:39.829Z, after the ledger cut. **So no view-arm key has
ever been swept: the snapshot `times` and the cumulative row count are the
same population, and step 4's after-count can be compared against either.**

`note_curiosity` by writer, all-time: `mind.residents` 7,210,
`brain.tools.memory` 16, `brain.mind_loop` 42 — the view rows are all
`mind.residents` with `origin='brain.social.moment'` (5,938 of 5,938).

**One correction to CLAUDE.md's line "every `curiosity.<slug>` row reads
`writer=mind.residents`":** 353 of 354 do. The exception is
`state.curiosity.whose-first-calf-is-k47-and-how-many-so-c9163781`, whose
`writer` is `mind.inner_life` — the reading faculty rewrites a row it
resolves (`inner_life.py:1064`, `store.set(... writer=WRITER)`), so the
`writer` column on a `curiosity.*` row says who LAST wrote it, not who armed
it. Query: `SELECT key, writer FROM state WHERE key LIKE 'curiosity.%' AND
writer <> 'mind.residents';` → one row.

---

### 0.2 Deliverable 2: the reading faculty's searches of `view.*` arms

**Its row, by name: `source='route'`, `event='mind.inner_life'`, `writer=
'mind.inner_life'`** — one row per PASS, never per tick
(`brain/src/brain/mind_loop/inner_life.py:1490-1506`, `LEDGER_SOURCE='route'`
and `LEDGER_EVENT='mind.inner_life'` at `:82-83`). `source` is a CHECK
constraint that has no `inner_life` value, which is why the row rides
`route`; the `writer` column carries the faculty. **467 rows**, all-time,
`2026-10-15T06:01:04.877Z` → `2026-10-24T19:38:55.058Z`, all 467 with
`writer='mind.inner_life'`.

```sql
SELECT COUNT(*) FROM ledger
 WHERE source='route' AND json_extract(json,'$.event')='mind.inner_life'
   AND ts < '2026-10-24T19:50:00Z';                                  -- 467
SELECT json_extract(json,'$.trigger'), COUNT(*) FROM ledger
 WHERE source='route' AND json_extract(json,'$.event')='mind.inner_life'
   AND ts < '2026-10-24T19:50:00Z' GROUP BY 1 ORDER BY 2 DESC;
```

Triggers, 467 of 467: `conversation_ended` 217, `briefing` 120,
`scene_change` 85, **`quiet_pressure` 45** (the "research an open curiosity"
trigger of brief 181 step 1(d)). 210 of 467 reached the engine (a `state`
key); `research=true` on 11 of the 15 rows that carry the key at all.

**THE ANSWER: 0 of its searches can be attributed to a `view.*` arm, or to
any arm, and the reason is that no row anywhere records a search's subject.
This is a MISSING PATH, not a zero — and it is a path that FIRES.** The
distinction the brief asked for, stated three ways:

1. **The searches exist and are counted.** `tool_call` rows
   (`writer='brain.tools.registry'`, `source='gateway'`): **24 `web_search`
   calls on session `reachy-iv`** — the faculty's own hidden session,
   `deliver.PROPOSER_SESSION` — of 26 `web_search` rows and **70 `tool_call`
   rows in the whole store**; 64 of those 70 are on `reachy-iv`, the other 6
   on `reachy` (the robot's conversational session, not this faculty). Plus
   12 `web_fetch` (7 ok, 5 not), 20 `recall_memory`, 3 `briefing_read`.
   ```sql
   SELECT json_extract(json,'$.tool'), json_extract(json,'$.session_id'),
          json_extract(json,'$.ok'), COUNT(*), MIN(ts), MAX(ts)
     FROM ledger WHERE json_extract(json,'$.event')='tool_call'
      AND ts < '2026-10-24T19:50:00Z' GROUP BY 1,2,3 ORDER BY 4 DESC;
   ```
   **This instrument is ARRIVING, so 24 is a FLOOR and not a total.** The
   first `tool_call` row in the store is `2026-10-23T00:31:11.559Z`, while
   the faculty's first pass row is `2026-10-15T06:01:04.877Z`: only **25 of
   the 467 passes** happened in the window the row exists for. (CLAUDE.md
   records why — 256, 2026-10-22: a two-positional store double let the
   `tool_call` row never be written in production, the TypeError swallowed by
   fail-open.) 24 searches over 25 passes is about one search per pass.
2. **The subject is not on the search row, by design.** `tool_call` carries
   `arg_keys` — the argument NAMES only. Over all `web_search` rows the
   distinct values are exactly `["query"]` and `["max_results","query"]`:
   the query TEXT is never written ("never a word of text").
3. **The subject is not on the pass row either, and the picker does not pick.**
   The pass row's full key census (467 rows) is `at, blocked, capped,
   declined, discharged, effects, event, for_s, malformed, max_tool_calls,
   ms, research, run_id, state, ticks, timeout_s, trigger, used, why` —
   **no curiosity key, no subject, no topic**. And `research` is a BUDGET
   flag (ten calls, five minutes — `_budget`, `inner_life.py:1372-1395`),
   not a subject. The quiet pass's observation is a **constant string**:
   `QUIET_OBSERVATION = "It is quiet. Pick one of your open questions and
   find something out."` (`inner_life.py:561-563`, built in one place by
   `quiet_trigger` at `:567-570`, handed to the turn as
   `text=trigger.observation` at `:1410`). **The faculty does not pick the
   curiosity; the model does, from its context, and nothing writes down
   which one.** `brief.top_curiosity` (`brain/mind_loop/brief.py:498-503`)
   does rank open arms by salience, but its two callers (`:394`, `:546`) are
   the conversational brief's `ON MY MIND` line, not this faculty.

**The only rows this faculty writes that NAME a curiosity key**, and they are
how I can state the 0 as a measurement rather than an absence:

| event | rows | writer | source | which keys |
|---|---|---|---|---|
| `inner_life.resolved` | **1** | `mind.inner_life` | `route` | `curiosity.whose-first-calf-is-k47-and-how-many-so-c9163781` |
| `inner_life.detailed` | **0** | `mind.inner_life` | `route` | — |

```sql
SELECT json_extract(json,'$.event'), json_extract(json,'$.key') FROM ledger
 WHERE json_extract(json,'$.event') IN ('inner_life.resolved','inner_life.detailed')
   AND ts < '2026-10-24T19:50:00Z';
```

So: **0 of the 32 `curiosity.view.*` arms has ever been the subject of a
recorded act by the reading faculty, out of exactly 1 subject-naming act in
the store — which named a `WONDER`-born curiosity, not a view arm.** Of 354
curiosity keys, 1 has ever been resolved by this faculty.

And the distinction the brief asked me to state explicitly: **both of these
are paths with a real writer, not vocabulary constants with no assignment
site.** `inner_life.resolved` is written at `inner_life.py:1069-1072` and has
fired once; `inner_life.detailed` is written at `inner_life.py:1128-1132`
(task 258's `DETAIL` grammar line, `:355`) and **has fired zero times of zero
opportunities** — a built path that has never been taken, which is a
different finding from a name nothing writes. Neither is the
declared-and-unwired fault.

**What this means for gx10-2's step 3** ("Reading does not web-search a
glance"): the skip is worth building, but there is **no before-figure to
improve on and no way to confirm the after** — the picker is the model inside
the pass, and the only lever on it is what the context offers. If the skip is
to be observable, the pass must record the arm it acted on. That is a finding
for the planning session, not a change I made.

---

### 0.3 Deliverable 3: THE ROOM GAP — leaving the room payload and returning

#### 0.3.1 The source I used, and why it is not the room payload's history

**The room payload has no history and carries no gap field.** `state.room_now`
is one row, overwritten (`RoomStage._write_state`, `room.py:1048-1056`,
`store.set('state', ROOM_STATE_KEY, …)`), so a label's past presence cannot be
read from it. And the per-object entry in that payload has exactly **ten
fields** — `key, label, confidence, bearing_rad, bearing_deg, frame, yaw_deg,
yaw_frame, head_yaw_deg, pose_age_s` (`perception/room.py:761-772`, read this
hour) — **no `since_last_seen_s` and no age of absence**. The 19:47Z
amendment's citation is exact, verified line for line.

**So I built the room payload's membership history from its own membership
rule.** `room_now.objects` is `self.objects.model.admitted()` and nothing else
(`room.py:758`, inside `_objects` at `:735`). An entity becomes admitted in
exactly one place and that place writes `object.enter`
(`objects.py:798-805`); an admitted entity is removed in exactly one place
and that place writes `object.leave` (`objects.py:862-868`). There are only
two `del self.entities[key]` sites in the module (`:860`, `:865`) and the
first is the never-admitted half, which was never in the payload. **A LABEL is
in the room payload iff at least one key with that label is admitted**, so the
enter/leave pair folded per label IS the room's own presence of the label.

The source, named: **the `object.enter` / `object.leave` ledger event pair,
`source='perception'`, `writer='perception.objects'`** — 132,192 enters and
197,762 leaves under the cut, over 132,175 distinct keys and **30 distinct
labels**. Not the room payload (no history), not `object.re_mint` (a tracker
event, reported separately in 0.5 and labelled as such).

**DEFINITION, as SQL.** A label's present-key count is a running sum over its
own enter/leave stream; LEAVING is the row that takes it to 0 and RETURNING is
the row that takes it off 0.

```sql
WITH ev AS (
  SELECT ledger.ts AS ts, ledger.id AS id,
         json_extract(ledger.json,'$.event') AS event,
         json_extract(ledger.json,'$.key')   AS k,
         json_extract(ledger.json,'$.label') AS label
    FROM ledger
   WHERE ledger.source='perception'
     AND json_extract(ledger.json,'$.event') IN ('object.enter','object.leave')
     AND ledger.ts < '2026-10-24T19:50:00Z'
), delta AS (
  SELECT ts, id, label, k,
         CASE event WHEN 'object.enter' THEN 1 ELSE -1 END AS d FROM ev
), run AS (
  SELECT *, SUM(d) OVER (PARTITION BY label ORDER BY ts, id) AS present FROM delta
)
-- LEAVING   the room payload: the label's last admitted key goes
SELECT * FROM run WHERE d = -1 AND present = 0;
-- RETURNING to the room payload: a key is admitted while the label had none
SELECT * FROM run WHERE d =  1 AND present = 1;
-- THE GAP: a RETURNING row's ts minus the immediately preceding LEAVING row's
--          ts, same label.
```

**Why the published figures were computed in Python and not from that SQL,
stated as the choice it is.** The running sum above goes NEGATIVE on this
store, because **65,958 of the 197,762 leaves have no enter for their key**:
each perception start adopts the whole durable table — `objects.rehydrated`
says `rows: 1000` on every one of its 86 rows — and `ObjectModel.adopt` sets
`admitted=True` with **no `object.enter`** by design ("this row was admitted
once already and is being re-read, not re-seen"). Those keys are in the room
payload from the adoption and leave it with a row. So each key's presence
interval was built explicitly — `[its enter, its leave]`, or
`[the preceding tick_started, its leave]` for an adopted key — the intervals
unioned per label, and the gaps taken between merged intervals. The script is
`/home/ryan/b277/scratch/agent-e/room_gap.py` (first line `AGENT-E 277 step 0`),
over a dump of the one query above plus `tick_started`/`tick_stopped`.
Bookkeeping, all printed by the script: 45 duplicate enters while already
present (ignored), 65,958 adopted-key seeds, **0 leaves with no preceding
`tick_started`**, 343 intervals still open at the cut (closed at the cut).

**What is counted, and the exact discriminators rather than thresholds.**
1,233 raw gaps partition into four, with no remainder:

| class | n | in the distribution? |
|---|---|---|
| return is a real `object.enter`, no `tick_started` inside the gap | **1,037** | **YES — the published distribution** |
| return is a real `object.enter`, a `tick_started` inside the gap | 63 | no: perception was down or restarted inside the gap, so the room was not observed and the gap is not a room gap |
| return is a rehydration seed, no restart inside | 126 | no: the "return" is the adoption of a durable row, not a sighting |
| return is a rehydration seed, restart inside | 7 | no, both reasons |

**ABSENT IS NOT ZERO, and the never-seen count is its own figure.** 30 labels
have any room presence at all; **22 of them have exactly ONE presence interval
and therefore no gap** — they entered the room and never left it, so they are
NEW once and never again, and they contribute **0** to the distribution rather
than a 0-second gap. The 8 labels that ever left and came back are the whole
population of the distribution: `pen` 672, `bottle_cap` 129, `globe` 93,
`wine_glass` 85, `candle` 35, `closet` 14, `helmet` 8, `bottle_opener` 1 =
1,037. **Distinct labels = 8; leave→return events = 1,037.**

#### 0.3.2 The trap the coordinator named: commit `e61395f3` / brief 237

**It does not affect these rows, and the reason is that it is a different
writer.** `e61395f3` (2026-10-19T15:10:11Z, an ancestor of `6983c458`) moved
the event drain above `RoomStage._maybe_write`'s early return. That drain is
`self._ledger_event(event)` over **`self.persons.last_events`**
(`room.py:1033-1034`); `_ledger_event` has exactly two call sites in the
repo, `:632` (the lighting event) and `:1034` (the persons drain), and
neither carries an object event. `object.enter`, `object.leave` and
`object.re_mint` are written by **`ObjectsStage._drain_events`**
(`objects.py:1311-1336`, `self.store.append(...)` direct), which is called at
`objects.py:1069` and `:1116` — **above every early return in
`ObjectsStage.__call__`**, including `if self.detector is None: return` and
`if not self._due(now): return`. So no object event has ever depended on the
room stage deciding to write `state.room_now`, and the all-time figures
are not a two-era mixture.

I measured the control anyway rather than arguing it: gaps whose return is at
or after the commit's own timestamp are **n = 64**, p50 **1,191.0 s** — which
is the seven-day figure's neighbourhood (n = 84, p50 640.8 s) and not a
different regime, exactly as the writer argument predicts. **gx10-2 should
write the bound from the all-time figures below, unbounded; no era cut is
needed on this source.**

#### 0.3.3 THE DISTRIBUTION — all-time and last seven days, side by side

Nearest-rank, `n` beside every quantile. Seconds.

| | **all-time** (42 d) | **last 7 days** |
|---|---|---|
| **n** | **1,037** | **84** |
| distinct labels | 8 | 5 |
| min | **0.077** | 2.856 |
| **p50** | **187.999** | **640.793** |
| p75 | 1,467.128 | 4,057.495 |
| p90 | 10,578.209 | 25,702.262 |
| p95 | 25,111.536 | 68,890.345 |
| p99 | 84,985.877 | 147,218.104 |
| max | 215,153.461 | 147,218.104 |
| mean | 4,972.204 | 9,948.930 |

Counts below candidate bounds, **so the bound is picked by its quantile and
not by analogy**:

| bound | all-time: n below / 1,037 | share | 7 d: n below / 84 | share |
|---|---|---|---|---|
| 5 s | 26 | 2.5% | 1 | 1.2% |
| 10 s | 69 | 6.7% | 2 | 2.4% |
| 20 s | 119 | 11.5% | 4 | 4.8% |
| **30 s** | 176 | **17.0%** | 8 | 9.5% |
| **60 s** | 295 | **28.4%** | 12 | 14.3% |
| **120 s** | 419 | **40.4%** | 18 | 21.4% |
| **300 s** | 599 | **57.8%** | 29 | 34.5% |
| 600 s | 689 | 66.4% | 39 | 46.4% |
| **900 s** | 732 | **70.6%** | 46 | 54.8% |
| 1,800 s | 798 | 77.0% | 52 | 61.9% |
| 3,600 s | 851 | 82.1% | 62 | 73.8% |
| 7,200 s | 906 | 87.4% | 68 | 81.0% |

Read the table as "a bound of B suppresses the share in the column": a 300 s
bound refuses 57.8% of all-time leave→return events as not-new and admits
42.2%.

Per label, all-time, because the pooled figure is not evenly sourced —
**`pen` is 672 of the 1,037 (64.8%)**:

| label | n | p50 | min | max |
|---|---|---|---|---|
| pen | 672 | 189.9 | 0.08 | 124,026.1 |
| bottle_cap | 129 | 88.5 | 6.94 | 99,169.1 |
| globe | 93 | 269.0 | 0.32 | 143,156.6 |
| wine_glass | 85 | 202.5 | 3.08 | 215,153.5 |
| candle | 35 | 49.9 | 9.58 | 21,990.2 |
| closet | 14 | 1,478.3 | 4.79 | 79,642.1 |
| helmet | 8 | 640.8 | 92.35 | 124,552.0 |
| bottle_opener | 1 | 7,934.9 | 7,934.86 | 7,934.9 |

Last seven days, per label: `pen` 51 (p50 324.7), `bottle_cap` 14 (543.7),
`closet` 12 (1,478.3), `helmet` 4 (640.8), `wine_glass` 3 (25,111.5).

#### 0.3.4 Do all-time and seven days differ enough to matter? YES, at the median

**The seven-day p50 is 640.8 s against the all-time 188.0 s — 3.4x — on
n = 84 against n = 1,037.** That is enough to matter for any bound chosen near
the median, and the two series would hand gx10-2 bounds a factor of three
apart. The shift is **not** composition: `pen` is 64.8% of the all-time
sample and 60.7% of the seven-day one, and its own p50 moved 189.9 → 324.7 s,
so the same labels are returning more slowly in the recent window.

**Which one to write the bound from: the ALL-TIME series, n = 1,037.** The
seven-day sample cannot carry a tail quantile — at n = 84 the nearest-rank
p99 is the maximum, a single observation (147,218.104 s appears as p99 and as
max in the same column), and p90 upward rests on fewer than nine points.
Quote the seven-day p50 as the sensitivity check it is, in the derivation,
and say which window the constant came from. That is gx10-2's call; both
series and both n's are above so it can be made by quantile.

**One caution the number carries, which is mine and not the brief's.** This
distribution is 8 labels, and **five of them — `bottle_cap`, `bottle_opener`,
`candle`, `globe`, `wine_glass` — have no `curiosity.view.object.*` arm at
all.** The bound is therefore being derived from the behaviour of labels that
have never armed a curiosity, and applied to a population (0.1.1) that is
22/25 labels with zero gaps. That is not an argument against the bound; it is
the reason the bound works, and it is 0.4.

---

### 0.4 What the census says about the brief's two faults

**Fault (1), "a new KEY is not a new object": measured, and it is the whole
of the traffic.** 22 of 25 arms are for labels with ONE room interval and no
gap — never absent from the room payload once in 42 days — and those 22 hold
**5,012 of 5,020 arming events (99.84%)**. The three arms whose labels do
come and go hold **8** events between them (`pen` 4, `helmet` 2, `closet` 2).
`glasses` alone armed **1,931** times for a label that has never left the
room. The arming is driven by the tracker re-minting a key near the bearing,
not by anything arriving.

The mirror of it: **the five labels with the most room gaps have no arm at
all.** Objects that genuinely leave and return — a bottle cap, a candle, a
globe, a wine glass — never armed a curiosity, while the furniture armed
thousands. **The present writer is close to anti-correlated with the question
it is supposed to be asking**, and a room-gap bound of any size at all
inverts that: it retires 99.84% of the traffic and admits the labels that
actually move.

**Fault (2), "the question is not a real open question": the consumer side is
in 0.2** — one recorded act on one curiosity in the store's history, and it
was not a view arm. I did not measure whether the questions are answerable;
I measured that nothing records an answer being sought.

### 0.5 THE FALLBACK: `object.re_mint.since_last_seen_s` is a TRACKER GAP

**Labelled, and it must not be read as a room bound.** This is the field the
19:45Z amendment asked for and the 19:47Z amendment demoted. Its citation is
verified exactly: `perception/src/perception/objects.py:569-571` writes
`"since_last_seen_s": (None if (now is None or last_seen is None) else
round(max(0.0, now - last_seen), 3))` on the `object.re_mint` payload;
`_forgotten_last_seen` is declared at `objects.py:489`, written at
`objects.py:854-855` inside `ObjectModel.tick` before the entity is deleted,
and read at `objects.py:586` by `_last_seen_of` (`:576`), which prefers a LIVE
entity's `last_seen` and falls back to the drop record. `row_keys.py:736`
documents it. **The brief's "verify this" is answered: the citation is right,
and what it describes is the tracker's own forget-and-re-mint clock, not the
room's.**

```sql
SELECT typeof(json_extract(json,'$.since_last_seen_s')), COUNT(*)
  FROM ledger WHERE source='perception'
   AND json_extract(json,'$.event')='object.re_mint'
   AND ts < '2026-10-24T19:50:00Z' GROUP BY 1;
```

**246,183 rows, 29 distinct labels, `real` on 246,183 — ABSENT on 0 of
246,183**, so there is no never-seen class to exclude here (the field is None
only when the process recorded no prior sighting, which never happened in
this store). The instrument itself is young: the first `object.re_mint` row is
`2026-10-14T15:50:20.937Z` (task 151 step 4), so this is 10 days and not 42.

| | all-time, all rows | all-time, `> 0` | 7 d, all rows | 7 d, `> 0` |
|---|---|---|---|---|
| **n** | **246,183** | **103,872** | **165,604** | **73,761** |
| **exactly 0.0** | **142,311 (57.8%)** | 0 | 91,843 (55.5%) | 0 |
| min | 0.000 | 1.000 | 0.000 | 1.000 |
| p50 | **0.000** | 5.508 | 0.000 | 5.281 |
| p75 | 3.153 | 39.553 | 3.273 | 37.780 |
| p90 | 43.209 | 128.384 | 44.297 | 118.891 |
| p95 | 104.517 | 272.082 | 102.845 | 248.848 |
| p99 | 616.362 | 1,840.454 | 557.502 | 1,516.408 |
| max | 81,280.380 | 81,280.380 | 81,280.380 | 81,280.380 |

**And here is the proof, in one figure, that a room bound must not be written
from this: the tracker gap's median is ZERO. 142,311 of 246,183 re-mints
(57.8%) happened with `since_last_seen_s` exactly 0.0** — a key was minted for
a label while another instance of that same label was being seen on that very
tick. The label never left the room; only the track did. A bound written from
this column would be at or near zero and would admit everything, which is
the failure mode the amendment was ruled to prevent. The `> 0` subset's p50
is 5.5 s, still two orders of magnitude below the room gap's 188.0 s.

`held=true` on 212,112 of 246,153 and `prior_sighted=false` on only 411 — so
these are overwhelmingly re-mints over a label the process was watching, not
rehydration artefacts.

### 0.6 Three things I found wrong in the sources, with the query or line

1. **`perception/objects.py:864` and `persistence.py:489-491` are stale
   present-tense prose.** Both say the object-leave branch cannot be reached:
   `:864` "Unreachable on this slice; `Viewpoints` is frozen at one", and
   `object_should_leave`'s docstring "Returns False for every real input on
   this slice, because `head_positions_since_seen` cannot leave 0". **There
   are 197,762 `object.leave` rows**, `2026-09-15T02:34:58.674Z` →
   `2026-10-24T19:48:27.195Z`:
   ```sql
   SELECT COUNT(*), MIN(ts), MAX(ts) FROM ledger WHERE source='perception'
    AND json_extract(json,'$.event')='object.leave';
   ```
   `ObjectModel.bump_viewpoint` (`objects.py:807`) is called by
   `body_pose.py:677`, and that method's own docstring at `objects.py:824-830`
   says so in capitals — "THIS IS THE CALL `persistence.object_should_leave`
   HAS BEEN WAITING FOR" — so the file contradicts itself eleven lines apart.
   Undated prose, so not even a log. **It matters here because that branch is
   the sole writer of the one event this section's distribution rests on**: a
   reader trusting either comment would have concluded the room gap is
   unmeasurable.
2. **`state.curiosity.*` is not all `writer='mind.residents'`** — 353 of 354;
   see 0.1.2 for the row and the query.
3. **`times` is absent on 144 of the 322 "other" curiosity rows**, so the
   1,330 figure is over 178 of 322. See 0.1.

### 0.7 What I did not do

- No code changed, no test run, no restart, no push, nothing committed or
  staged (the one `git add -N` for `record_check`'s population was reset; see
  the report).
- **The room gap could not be measured from the room payload itself** (no
  history, no field) and was measured from the enter/leave pair instead, with
  the membership argument in 0.3.1. If the planning session wants the gap read
  from the payload directly, perception has to write it, and that is a brief.
- The distribution rests on **8 labels**; 22 of the 30 labels with any room
  presence contributed no gap because they have never been absent. No
  threshold was used to get there — the discriminator is "has a second
  presence interval", which is exact.

## Steps 1-4 (gx10-2, 2026-10-24)

### 1. The bound, and why p90

`brain/src/brain/social/moment.py` now declares:

    VIEW_NEW_AFTER_S = 10578.2

**It is section 0.3.3's all-time p90 of the room leave-to-return gap**, n
1,037 over 42 days, nearest-rank, folded by gx10-1 from `object.enter` /
`object.leave` per label. Written from the ALL-TIME series on gx10-1's
instruction; the last-7-day series (n 84, p50 640.8 s against all-time
188.0 s) is quoted as the sensitivity check only, and its p90 is 25,702.3 s
— higher than this bound, so under recent conditions this value admits MORE
than the recent data would. The bound errs toward arming.

**Why p90 and not the median.** The bound governs RETURNS ONLY. A label the
map has never held has not been seen since the map was seeded and is new
whatever this number says, so a large bound cannot suppress a genuinely
first-time object; it can only delay re-asking about something already seen,
which is the noise Ryan named. The cost is one-sided and the generous
direction is up. p50 (188.0 s) would have admitted a return after three
minutes as a new object, which is the flicker regime: 57.8% of all observed
gaps are under 300 s.

**The caution travels with the number** (section 0.3.4, and it is gx10-1's
finding rather than mine): the distribution comes from 8 labels, five of
which never armed anything, while 22 of the 25 `view.object` arms are for
labels with exactly ONE room interval and no gap at all — 5,012 of 5,020
arming events, 99.84%, `glasses` alone 1,931 times for a label that has
never left the room. **So a bound of any size inverts this population
rather than trimming it, and the exact value matters far less than its
existence.** It is written from the measured series anyway, because a number
chosen by analogy is what the rule forbids. The constant carries all of this
at its definition, not only here.

### 2. New means new to the ROOM

`interesting_view` compared KEYS against the previous payload. It now takes
the label memory, a clock and the bound, and admits an object only when it
is in view AND its LABEL is new — absent from the map, or last seen at least
the bound ago. The key comparison is gone.

`Moment` keeps `_label_last_seen` beside the `_room_seen` payload it already
kept, on the brain's clock. Both are seeded from the first room payload
after boot and **nothing in that payload is an edge**, so a restart does not
re-ask about the furniture; the map is stamped AFTER the verdict, because
stamping first would make every label zero seconds old for ever.

With no map or no clock the reader REFUSES rather than admits. An unbuilt
memory must not re-open the thing it was built to close: defaulting to "new"
would have made the narrowed writer arm on every object on every tick, which
is worse than the fault. That is pinned.

**The defect reproduced on the pre-fix code, same fixture, both directions:**

    PRE-FIX,  lamp re-keyed one second later: (True, 'object', 'lamp')
    POST-FIX, same fixture:                   (False, None, None)

### 3. The question names the event, and the arm says how it was born

`"What changed about <label>?"` → `"A <label> has appeared where there was
none"`. Nothing had changed about the lamp; it had been re-keyed.

`mind.residents.VIEW_ORIGIN = "view"` is the one constant the writer
(`social/moment.py`) and the reader (`mind_loop/brief.py`) share; neither
spells it. `arm_curiosity` grew an `origin` parameter defaulting to the
faculty, so every existing caller is unchanged, and the ledger row now
carries `payload["origin"]` rather than a second spelling of the same fact.

### 4. Reading does not web-search a glance

The picker is `brain/src/brain/mind_loop/brief.py:top_curiosity` — the
function that puts one open curiosity in front of the inner life's research
pass (4.2). It now skips `origin == VIEW_ORIGIN`. View arms were 81.7% of
all arming events (section 0.1), so the pass was mostly being offered
glances.

Skipped at the PICKER and not at the arm: the arm is still what makes the
robot dwell and what the night reads. Only research is wrong to take it. An
arm with no origin, or an unfamiliar one, stays eligible, so the back
catalogue is not quietly dropped.

**THE AFTER-READ FOR THIS STEP CANNOT BE TAKEN, and that is gx10-1's finding
in section 0.2, not an omission here.** There is no before-figure: the quiet
pass hands the model a constant observation and the MODEL picks which open
question to chase, so nothing records which arm it acted on. 0 of 467
`mind.inner_life` rows name a `view.*` subject, and that is a MISSING PATH
on a path that fires, not a zero. The picker-skip test pins the code; a live
after-read cannot distinguish "skipped a view arm" from "never considered
one". Making the pass record its chosen arm is a rider or its own brief and
is not done here.

### 5. Tests, and what was red first

`tests/rules/test_277_an_object_earns_a_curiosity_only_when_it_is_new.py`,
17 arms: the bound's value, the re-key refusal, the return past the bound,
just-under against just-over, a never-seen label, out of view, the refusing
fallback, the activity path unchanged, `seen_labels` against a junk payload,
the five seeding arms through `Moment._interesting_view`, and the three
picker arms.

**Exact equality at the bound is deliberately NOT asserted.** `(T0 +
VIEW_NEW_AFTER_S) - T0` is 10578.199999999953, not 10578.2, so an arm
pinning the `>=` branch at the nominal bound would pin a floating-point
artefact of the stamps it chose and flip with a different `T0`. The arm
asserts one second either side instead, which pins the comparison and not
the arithmetic.

**Two existing arms went red and were updated rather than worked around.**
`test_social_explore_restlessness.py`'s direction-filter arm called
`interesting_view` with no map, so the refusing fallback caught it; it now
passes an EMPTY map, which makes its mug new on any bound and leaves the
direction filter as the only thing those three assertions can be testing.
The second was a SIGNATURE PIN asserting `params == {"room", "previous"}`,
written to stop a head pose being added to this filter. It fired correctly.
The set is widened to the five parameters with the reason, and a second
assertion now states the invariant the pin exists for directly: no parameter
whose name carries `yaw`, `pose` or `head`.

Suite: `tests/rules` **7216 passed, 23 skipped** (7199 before this landing;
+17 is exactly this file, and the two repaired arms were already counted).

### 6. Owed, and one finding handed on

- The after-count a day after the publish (step 5), against section 0.1's
  before-table. Existing `view.object.*` rows are LISTED in section 0.1.1
  and LEFT: a memory reset is Ryan's (decision 14).
- The step 3 after-read is not takeable; see above.
- **Two comments in `perception/` claim in the present tense that the sole
  writer of the event this whole distribution rests on is unreachable.**
  `objects.py:864` says "Unreachable on this slice; `Viewpoints` is frozen
  at one" and `persistence.py:489-491` says `object_should_leave` "Returns
  False for every real input on this slice", while `objects.py:824-830`'s
  docstring eleven lines above says "THIS IS THE CALL
  `persistence.object_should_leave` HAS BEEN WAITING FOR ... It stops being
  free the moment the head moves" and `self.viewpoint += 1` is right there.
  gx10-1 reports 197,762 `object.leave` rows. Both stale comments verified
  in the tree by gx10-2 at the lines quoted. **Not touched here**: they are
  under `perception/`, which would make this receipt FULL for a comment
  edit. Handed to planning as a candidate brief.
