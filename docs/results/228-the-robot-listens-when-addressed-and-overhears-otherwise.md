# 228: the robot listens when addressed, and overhears otherwise

Boxes: gx10-1 (section 1, step 0's census) and gx10-2 (sections 2 onward,
steps 0's tree half and 1, and step 5's tests).
Brief: `docs/tasks/228-the-robot-listens-when-addressed-and-overhears-otherwise.md`.
Serves `docs/architecture/personality.md` section 2.5 (hearing), section 3.2
(openness) and section 3.3 (answering).

**Audit rows moved by the step 1 push: 2.5, 3.2 and 3.3**, each annotated IN
THE TREE, NOT YET LIVE, because gx10-1 holds the robot and publishes. The
census push before it moved NONE, deliberately: a census measures the system as
it stands and changes nothing the robot does (that sentence is section 1's and
is kept below as written).

**THREE CORRECTIONS THIS CENSUS MAKES TO THE BRIEF, read at the writer and the
running process rather than from the defaults** (detail in 1.4):

1. **The three gates are NOT all in shadow.** `BRAIN_GATE_REST=enforce` is live
   and the rest gate really refused 5 of his voice turns this week. The brief's
   "What exists" says all three are in SHADOW and "admit everything"; that is
   true of the CODE DEFAULTS and false of the robot. The brief's amendment of
   2026-10-22 08:32Z inherits the error from this box's own first report, which
   said "the gates are in shadow" before the modes had been read -- so the
   structural reason for the `overheard` zero is **not** "the gates are in
   shadow" but that nothing in the live system can write that row (1.1).
2. **`turns.source='overheard'` is not an all-time zero**: 16 rows exist
   (2026-09-13 to 2026-09-15, the conformance bench). They are the non-zero
   positive control the week's zero needed and did not have.
3. **`turns.source` is DECLARED for seven values**, not four plus NULL: the
   CHECK constraint on `turns` admits `NULL, 'voice', 'web', 'overheard',
   'social', 'presence', 'iv_proposal', 'iv_proposal_deliver'`. So `presence`,
   `iv_proposal` and `iv_proposal_deliver` are declared by the schema and
   unnamed by the project's ruled classification (voice/web/social/overheard
   plus NULL) -- three robot paths a population filter written from the rule
   alone will not know about.


## 1. Step 0, gx10-1's half: the census by message

Box: **gx10-1**, read-only, 2026-10-22 08:25Z to 08:4xZ (`date -u` taken in the
same call as every sentence below that says "now"). Serves
`docs/architecture/personality.md` **section 2.5** (hearing: overheard speech is
never answered unless the robot is addressed), **section 3.2** (openness: engaged
is the state in which it listens without its name) and **section 3.3**
(answering). **No audit row of `personality.md` moved in this section and none
should: a census measures the system as it stands and changes nothing the robot
does.** The rows 228 will move when steps 1 to 5 land are `| 2.5 | addressed
classification by the decision engine (D1) | LIVE |` (whose note reads
"**Shadow**: it classifies and writes rows on the robot, and its verdict reaches
no gate -- the gate row still admits everything", which this census confirms for
the floor gate and REFUTES for the rest gate, below), `| 3.2 | openness | LIVE |`
and `| 3.3 | answering (glance, perk) | LIVE |`.

**Window.** `[2026-10-15, 2026-10-22)`, bucketed per **UTC day**, which is the
boundary every table below uses. The robot's scheduler runs on
`America/Vancouver` (`brain/src/brain/scheduler/jobs.yaml`'s `timezone`), so a
UTC day is **not** his day; census 3 carries both bucketings so the difference is
visible. Store, read-only:
`sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'`.

**The `json_type` control.** Every row read below is `json_type(json)='object'`
(475,835 of 475,835 `source='gateway'` rows in the window). The 5.2 percent
double-encoded population is `writer='model_gateway'` and no query here touches
it, so `json_extract` is not silently NULL on any figure in this section.

### 1.1 Census 1: overheard rows per day -- a STRUCTURAL zero

```sql
SELECT substr(ts,1,10) day, COUNT(*) n FROM turns
 WHERE source='overheard' AND ts >= '2026-10-15' AND ts < '2026-10-22'
 GROUP BY 1 ORDER BY 1;          -- 0 rows
```

| UTC day | overheard turns | all his + the robot's turns that day (denominator) |
|---|---|---|
| 2026-10-15 | 0 | 292 |
| 2026-10-16 | 0 | 309 |
| 2026-10-17 | 0 | 234 |
| 2026-10-18 | 0 | 138 |
| 2026-10-19 | 0 | 377 |
| 2026-10-20 | 0 | 156 |
| 2026-10-21 | 0 | 136 |
| **total** | **0** | **1,642** |

The denominator column is the whole `turns` population for the day, by source:

```sql
SELECT substr(ts,1,10) day,
  SUM(source IS NULL) null_src, SUM(source='voice') voice, SUM(source='web') web,
  SUM(source='social') social, SUM(source='presence') presence,
  SUM(source='overheard') overheard, COUNT(*) total
 FROM turns WHERE ts >= '2026-10-15' AND ts < '2026-10-22' GROUP BY 1 ORDER BY 1;
```

| UTC day | NULL | voice | web | social | presence | overheard | total |
|---|---|---|---|---|---|---|---|
| 2026-10-15 | 205 | 41 | 0 | 36 | 10 | 0 | 292 |
| 2026-10-16 | 200 | 67 | 0 | 32 | 10 | 0 | 309 |
| 2026-10-17 | 141 | 69 | 0 | 15 | 9 | 0 | 234 |
| 2026-10-18 | 78 | 51 | 0 | 5 | 4 | 0 | 138 |
| 2026-10-19 | 168 | 193 | 1 | 10 | 5 | 0 | 377 |
| 2026-10-20 | 87 | 44 | 0 | 17 | 8 | 0 | 156 |
| 2026-10-21 | 79 | 26 | 0 | 21 | 10 | 0 | 136 |

**The non-zero positive control, same query shape, all time.** The zero is a
reading and not a blind instrument: the same query over all time returns 16 rows,
so the column, the value and the writer have all worked.

```sql
SELECT substr(ts,1,10) day, COUNT(*) n, COUNT(DISTINCT session_id) s
 FROM turns WHERE source='overheard' GROUP BY 1 ORDER BY 1;
-- 2026-09-13|3|1   2026-09-14|3|1   2026-09-15|10|1
```

**The zero is STRUCTURAL, established at the writer and not from the zero.**

1. `turns.source='overheard'` has exactly **one** writer, `TurnEngine.overheard`
   (`brain/src/brain/turn/engine.py:1480-1507`, the literal `"source":
   "overheard"` at `:1499`).
2. It has exactly **one** caller: `brain/src/brain/body/server.py:594-607`, the
   `chat.overheard` branch. A tree-wide search for the frame finds **no
   production emitter**: `body/src/body/frames.py:215` defines
   `chat_overheard()` and `:1014` exports it, and nothing in `body/src` calls it.
   The only senders in the tree are the conformance bench
   (`bench/08/conformance_client.py:742`) and the mock
   (`bench/08/mock_robot_server.py:288`).
3. The 16 historical rows are consistent with that bench and not with the room:
   all 16 carry `writer='brain.turn'`, `run_id` NULL and the speaker tags
   `speaker_1` (7) and `speaker_2` (9) -- `speaker_2` is the literal in
   `conformance_client.py:744`. (They are in `session_id='reachy'`, the live
   session, which is a separate observation about that era's bench discipline and
   is recorded here only because it is what the control rests on.)
4. **The floor gate in shadow cannot produce one, and neither could it in
   enforce today.** Its AMBIENT drop path (`gates.py:2204-2220`) appends to an
   in-memory ring (`FloorTracker.overheard`, `maxlen` `OVERHEARD_RING`) and
   stirs rest; it writes no row. And a gate DROP reaches
   `engine.py:775-787`, which emits a null-run ack and a `turn_dropped` ledger
   row and **stores no `turns` row at all**. So "stored as `overheard` with the
   gate trace naming the state and the reason" (brief 228 step 1) is new
   behaviour, not a re-pointing of an existing path.

So the honest sentence is: **in this week the robot stored nothing as
`overheard`, because nothing in the live system can write that row** -- not "the
robot overheard nothing". The `modes` object on all 507 gate rows (section 1.2)
is the second half of the same proof: the floor gate admitted every turn it
judged, so no turn was ever a candidate for the row.

### 1.2 Census 2: the gates' shadow verdicts, and what ENFORCEMENT would have done

The verdict rows are `source='gateway'` with `$.kind='gate'`. **They carry no
`$.event` key** (0 of 4,503 all time), so a census of `$.event` files them in a
NULL bucket and reads as "no such rows". The NULL bucket of `$.kind` is censused
first, by a second key, as the rule requires:

```sql
-- the NULL-kind bucket of source='gateway' in the window, censused by $.event
SELECT COALESCE(json_extract(json,'$.event'),'<NULL>') ev, COUNT(*) n FROM ledger
 WHERE source='gateway' AND json_extract(json,'$.kind') IS NULL
   AND ts >= '2026-10-15' AND ts < '2026-10-22' GROUP BY 1 ORDER BY n DESC;
-- body.pose 294,018 | body.doa 165,407 | body.sfx 2,285 | body.rest 2,056
-- turn_request 1,497 | turn_marks 1,125 | swallowed_exception 869 | ...
-- rows with NEITHER $.kind NOR $.event: 0
```

475,328 NULL-kind + 507 `kind='gate'` = 475,835, and every NULL-kind row is named
by `$.event`, so the classification is complete in both directions.

**Keys, listed before any value is asserted** (`json_each`, recursing):

```sql
SELECT je.key, je.type, COUNT(*) n FROM ledger l, json_each(l.json) je
 WHERE l.source='gateway' AND json_extract(l.json,'$.kind')='gate'
   AND l.ts >= '2026-10-15' AND l.ts < '2026-10-22' GROUP BY 1,2 ORDER BY n DESC;
```

`gate` text 507, `kind` text 507, `modes` object 507, `ms` real 507, `reason`
text 507, **`rest` object 507**, `session_id` text 507, `trace` array 507,
`trigger` text 507, `admit` true 502 / false 5, `speaker` text 455 / null 52.
`$.rest` unpacks to `w` real 507 and `resting` false 506 / true 1. `trigger` is
`voice` on 507 of 507 (`_record` returns early on any other trigger,
`gates.py:2387`).

**The modes, read and not assumed:**

```sql
SELECT je.key, je.value, COUNT(*) n FROM ledger l, json_each(l.json,'$.modes') je
 WHERE l.source='gateway' AND json_extract(l.json,'$.kind')='gate'
   AND l.ts >= '2026-10-15' AND l.ts < '2026-10-22' GROUP BY 1,2;
-- floor shadow 507 | presence shadow 507 | rest ENFORCE 507
```

**Window against all-time control:** 507 gate rows in the window against 4,503
all time, first 2026-09-06T13:00:21.675Z, last 2026-10-22T05:44:39.126Z. Not
equal, so the bound filtered.

**Denominators.** 507 rows is the population of **gated voice frames**. The floor
gate ran on **502** of them; the other 5 were refused by the rest gate before the
floor was reached (`trace` length 2 on exactly those 5 rows, 3 on the other 502).
Per day:

| UTC day | gate rows | floor gate ran | `admit=false` |
|---|---|---|---|
| 2026-10-15 | 42 | 42 | 0 |
| 2026-10-16 | 70 | 70 | 0 |
| 2026-10-17 | 70 | 70 | 0 |
| 2026-10-18 | 54 | 53 | 1 |
| 2026-10-19 | 199 | 196 | 3 |
| 2026-10-20 | 46 | 45 | 1 |
| 2026-10-21 | 26 | 26 | 0 |
| **total** | **507** | **502** | **5** |

**The floor gate's verdicts by kind, per day** (the token is unpacked from the
`trace` ARRAY with `json_each`, never a guessed dotted path):

```sql
SELECT substr(l.ts,1,10) day, je.value floor_token, COUNT(*) n
 FROM ledger l, json_each(l.json,'$.trace') je
 WHERE l.source='gateway' AND json_extract(l.json,'$.kind')='gate'
   AND l.ts >= '2026-10-15' AND l.ts < '2026-10-22' AND je.value LIKE 'floor%'
 GROUP BY 1,2 ORDER BY 1, 3 DESC;
```

| UTC day | `floor:solo` | `floor:name` | `floor:classifier:respond` | `floor:shadow:margin:ambient` | day total |
|---|---|---|---|---|---|
| 2026-10-15 | 42 | 0 | 0 | 0 | 42 |
| 2026-10-16 | 66 | 4 | 0 | 0 | 70 |
| 2026-10-17 | 69 | 1 | 0 | 0 | 70 |
| 2026-10-18 | 52 | 0 | 1 | 0 | 53 |
| 2026-10-19 | 190 | 3 | 2 | 1 | 196 |
| 2026-10-20 | 45 | 0 | 0 | 0 | 45 |
| 2026-10-21 | 24 | 2 | 0 | 0 | 26 |
| **total** | **488** | **10** | **3** | **1** | **502** |

A token of the form `<gate>:shadow:<rest>` is written by `gates.py:1989` and
means **the gate would have dropped the turn and admitted it because it is in
shadow**. Everything else on that list is an ADMIT in its own right
(`Ruling(False, ...)` is admit; `Ruling(True, ...)` is drop --
`gates.py:2168-2225`).

**So: what enforcement would have done, in the week.**

```sql
SELECT je.value token, COUNT(*) n FROM ledger l, json_each(l.json,'$.trace') je
 WHERE l.source='gateway' AND json_extract(l.json,'$.kind')='gate'
   AND l.ts >= '2026-10-15' AND l.ts < '2026-10-22' AND je.value LIKE '%:shadow:%'
 GROUP BY 1 ORDER BY 2 DESC;
-- presence:shadow:empty-room 52 | floor:shadow:margin:ambient 1
```

- **The FLOOR gate in enforce would have refused exactly 1 of the 502 voice
  frames it judged (0.20 percent).** Everything else cleared a bypass or a
  respond verdict.
- **The PRESENCE gate in enforce would have refused 52 of 507 (10.3 percent)** --
  `presence:shadow:empty-room`, fifty times the floor gate's count. 228 does not
  touch the presence gate; this is recorded so a future enforce of it is sized
  before it is taken, not after.
- **The REST gate is already in ENFORCE and really refused 5** (the `admit=false`
  rows, reason `resting, no wake name (W=0.00 .. 0.15)`).

All-time control for the shadow tokens, same query shape:
`presence:shadow:empty-room` 327 (2026-09-12 to 2026-10-21),
`floor:shadow:classifier:ambient` 69 (2026-09-06 to **2026-09-21**),
`rest:shadow:stir` 25 (to 2026-09-25, before the rest gate went to enforce),
`floor:shadow:margin:ambient` 22 (2026-09-06 to 2026-10-19). The classifier arm
of the floor gate has produced no would-drop since 2026-09-21.

#### 1.2a The one thing the floor gate would have refused is the second half of an utterance Ryan addressed BY NAME

This is the load-bearing finding of census 2, and it is evidence about step 1's
design, not a defect in the gate.

The single `floor:shadow:margin:ambient` row of the week is ledger id 2193467 at
`2026-10-19T03:48:38.574Z`, `admit=1`, gate
`presence:present rest:awake floor:shadow:margin:ambient`. Reading the
neighbouring rows in id order:

| ts (UTC) | row |
|---|---|
| 03:48:36.760 | `kind='gate'`, `... floor:name` -- **the name bypass fired** |
| 03:48:36.761 | `turn_admitted`, and `stt_name_fixup` |
| 03:48:37.897 | `turn_cut` -- his speech was cut mid-utterance |
| 03:48:38.574 | `kind='gate'`, `... floor:shadow:margin:ambient` -- **would have dropped** |
| 03:48:38.575 | `turn_merged` |
| 03:48:38.583 | `turn_admitted` (the stored turn is at 03:48:38.582) |

So the frame the floor gate would have refused is the **continuation fragment** of
a turn whose first fragment carried the robot's name and was admitted by the name
bypass 1.8 s earlier. The floor gate has a continuation exemption
(`gates.py:2138-2140`, `Ruling(False, "floor:continuation")`) and it could not
apply: it tests `turn.supersedes_run_id`, and on a **brain-side merge** that field
is set by `_merge_locked` (`engine.py:1008`, called at `:878`) **after** the gate
has run at `:775`. The `turn_merged` row's own keys confirm the direction --
`supersedes_run_id` is text on 80 of 80 merge rows in the window, and the gate row
written one millisecond earlier shows the floor gate judged the fragment on its
own text with no continuation token. `floor:continuation` appears 0 times in the
window.

**For step 1 this cuts both ways and both are worth writing down.** With the floor
gate in ENFORCE and nothing else changed, that frame is refused and the second
half of a sentence Ryan addressed to the robot by name is lost (under 228, stored
as `overheard`). The state machine fixes it by construction -- after fragment 1
the state is OPEN with that speaker, so fragment 2 needs no name -- which is an
argument FOR the design. But it is a named trap for step 1's implementation: **the
exemption for a turn already in flight must cover a MERGE and not only a
`supersedes_run_id`**, or the one frame a week the old gate would have eaten is
the one the new one eats too. There were **80 merges in the window** against 10
name bypasses, so the population this touches is not small.

#### 1.2b What is NOT measurable: the counterfactual on the 488 solo rows

**488 of 502 (97.2 percent) of his voice frames cleared the floor gate on the
SOLO BYPASS**, which 228 removes (`gates.py:2170`; `FloorScore.solo` is
`n_present <= 1`). The obvious next question -- what the margin and the
classifier would have said on those 488 had the bypass not short-circuited them
-- **cannot be answered from the store.** `Ruling.detail` (`speaker`,
`n_present`, `n_speakers`, `E`, `gaze`, `A`, `theta`, `margin`, `classifier`) is
built at `gates.py:2157-2166` and is **not** written to the ledger row:
`_record` (`gates.py:2377-2413`) persists `kind, session_id, speaker, trigger,
admit, gate, reason, trace, modes, rest, ms` and nothing else. The detail reaches
the log line only. There is no state anywhere that would change this number, so
by the rule it is not an instrument: **the pre-landing distribution of A, theta
and the margin on solo turns is structurally unmeasurable from the record, and no
figure in this section should be read as one.** If step 6's publish read is to
compare against the week before, the quantity has to start being written now --
`A`, `theta`, `margin`, `n_present`, `gaze` and the classifier verdict on the
gate row -- or the comparison has no before.

### 1.3 Census 3: how often the robot's name appears in HIS turns

**His turns** are `turns.role='user' AND source IN ('voice','web')`. `social` is
the robot's, `presence` is the robot's, and NULL is every internal path.

**The names, resolved by IMPORT and not by reading the literal.** A computed
definition read as a literal comes back empty, and that fault has shipped here.
Run from outside the repo with `UV_PROJECT_ENVIRONMENT=.../.venv UV_NO_SYNC=1`
and `PYTHONPATH` built in its own statement over the four `src` dirs, asserting
`brain.turn.gates.__file__ == /home/ryan/Repos/Hexapod/brain/src/brain/turn/gates.py`
before any value was believed:

- `DEFAULT_WAKE_NAMES = ('Reggie', 'Reachy')` (`gates.py:147`)
- `SEEDED_WAKE_ALIASES = ('Richie', 'Ritchie', 'Reachie', 'Rachine', 'Ricci', 'Richia')`
  (`gates.py:166-169`, derived from `fixups.MISHEARD_AS_REACHY` minus whatever is
  already canonical)
- **`GateConfig().all_names` COUNT = 8**: `reggie, reachy, richie, ritchie,
  reachie, rachine, ricci, richia` (lengths 6, 6, 6, 7, 7, 7, 5, 6; `all_names`
  lower-cases and dedupes, `gates.py:420-427`). `GateConfig.from_env({})` gives
  the identical tuple.
- These are the LIVE values: `BRAIN_WAKE_NAMES` and `BRAIN_WAKE_ALIASES` are
  **ABSENT from the running brain child's environ** (pid 55179, the child of
  `brain.service` MainPID 55162 that holds 3 fds on `hexapod.db`; key presence
  only was read, no values printed), as well as from
  `/home/ryan/.config/hexapod/brain.env`.

**The matcher, driven against CONSTRUCTED strings before it was pointed at a
single row.** Word-boundary, case-insensitive,
`re.search(r"\b" + re.escape(name) + r"\b", text, re.I)` -- semantically the same
boundary as the shipped `gates.name_pattern` (`gates.py:793-803`), which is one
alternation over the same names with `\b` on both ends. 20 constructed cases, 0
mismatches:

| input (constructed, not from the store) | expected | got | matched |
|---|---|---|---|
| `reachy` | hit | hit | reachy |
| `Reachy,` | hit | hit | reachy |
| `hey reachy!` | hit | hit | reachy |
| `preachy` | NO | NO | - |
| `reachybot` | NO | NO | - |
| `Reggie?` | hit | hit | reggie |
| `robotic` | NO | NO | - |
| `REACHY` | hit | hit | reachy |
| `reachy's` | hit | hit | reachy |
| `un-reachy` | hit | hit | reachy |
| `reachy.` | hit | hit | reachy |
| `x-reachy-y` | hit | hit | reachy |
| `2026-10-17T05:00Z reachy` | hit | hit | reachy |
| `reachy2026` | NO | NO | - |
| `ritchie` | hit | hit | ritchie |
| `ricci` | hit | hit | ricci |
| `riccio` | NO | NO | - |
| `` (empty) | NO | NO | - |
| `robot` | NO | NO | - |
| `Robot, hello` | NO | NO | - |

The `preachy` rule holds, `robotic` does not hit, and the `\b` right edge was
driven against a digit (`reachy2026`), punctuation, and the inside of an ISO
stamp before the rows were read. **`robot` does not hit, because it is not in
`all_names`** -- see 1.3a.

**PRIVACY.** `turns.text` was read into the matcher's memory and matched. No
substring, no sample, no per-row length and no length distribution left the
process; the only outputs are the aggregate counts below and the names matched,
which are the robot's own names.

```sql
-- the population; the matching is done in Python, never in a shell pipeline
SELECT ts, source, text FROM turns
 WHERE role='user' AND source IN ('voice','web')
   AND ts >= '2026-10-15' AND ts < '2026-10-22';     -- 492 rows
```

**By UTC day** (the boundary used):

| UTC day | his turns (denominator) | carried a name | rate | per-name |
|---|---|---|---|---|
| 2026-10-15 | 41 | 0 | 0.0% | - |
| 2026-10-16 | 67 | 4 | 6.0% | reachy=4 |
| 2026-10-17 | 69 | 1 | 1.4% | reachy=1 |
| 2026-10-18 | 51 | 0 | 0.0% | - |
| 2026-10-19 | 194 | 4 | 2.1% | reachy=4 |
| 2026-10-20 | 44 | 0 | 0.0% | - |
| 2026-10-21 | 26 | 2 | 7.7% | reachy=2 |
| **total** | **492** | **11** | **2.2%** | **reachy=11** |

Denominator by source: `voice` 491, `web` 1. `text` was NULL on 0 of 492.
**Seven of the eight names were never spoken in the week**: every one of the 11
hits is `reachy`; `reggie, richie, ritchie, reachie, rachine, ricci, richia`
are 0 of 492 each. (That is a reading about the week, not about the alias list:
`stt_name_fixup` fired 10 times in the window, so a mishearing is rewritten to
`Reachy` before the row is stored, and the aliases would not be expected to
survive into `turns.text`.)

**The same 492 rows bucketed by `America/Vancouver` day**, so the other boundary
is on the record:

| Vancouver day | his turns | carried a name | rate |
|---|---|---|---|
| 2026-10-14 | 20 | 0 | 0.0% |
| 2026-10-15 | 51 | 2 | 3.9% |
| 2026-10-16 | 80 | 3 | 3.8% |
| 2026-10-17 | 53 | 0 | 0.0% |
| 2026-10-18 | 196 | 4 | 2.0% |
| 2026-10-19 | 41 | 0 | 0.0% |
| 2026-10-20 | 25 | 0 | 0.0% |
| 2026-10-21 | 26 | 2 | 7.7% |
| **total** | **492** | **11** | **2.2%** |

**All-time control, same query shape:** 4,504 of his turns, 118 carried a name,
2.6 percent. The window (492) is a strict subset of all time (4,504), so the
bound filtered.

**The word-boundary control:** bare-substring matching over the same 492 rows
also returns 11, so on this week's text the `\b` costs nothing and gains
nothing -- it is kept because `preachy` and `robotic` are the cases it exists
for and they did not happen to occur.

#### 1.3a Two findings census 3 produces that the brief's prose does not predict

**(i) `robot` is four times commoner in his speech than the robot's name, and it
is not a wake word today.** The brief's "What exists" names the openers as
"`reachy`, `robot`, and `all_names`' aliases"; the LIVE `all_names` is the eight
names above, **`Reggie` IS in it and the brief never mentions it**, and **`robot`
is NOT in it** -- step 1 adds it (`the floor gate's name bypass becomes opener 1
with 'robot' added to wake_names`). Measured over the same 492 rows with the same
word-boundary matcher:

| trigger set | his turns carrying it | rate |
|---|---|---|
| `all_names` today (8 names) | 11 | 2.2% |
| `\brobot\b` alone | 48 | 9.8% |
| either | 59 | 12.0% |

So adding `robot` multiplies opener 1's firing rate by **5.4x** (11 -> 59 of
492). **This is a sizing figure and NOT a false-open count**: the store holds no
label for "addressed", every one of these 492 turns was admitted and answered
(the floor gate is in shadow), and many of the 48 are plainly addressed to the
robot. What the figure does say is that `robot` is an ordinary English word in his
conversation in a way the robot's name is not, so opener 1's false-open rate after
step 1 is a quantity that has to be measured rather than assumed, and opener 1's
rows should carry which token opened them (name versus `robot`) so step 6 can
split them. The brief already asks this of opener 4 ("counted separately so its
false-open rate is known from day one"); on this week's numbers opener 1's
`robot` half needs the same treatment.

**(ii) The gate counted 10 and the store counts 11, and the difference is the
merge.** Census 2's `floor:name` fired on **10 FRAMES**; census 3 finds **11
stored TURNS** carrying a name. The timestamps settle it: ten of the eleven turns
match a `floor:name` gate row to the millisecond, and the eleventh is the merged
turn at `2026-10-19T03:48:38.582Z`, whose stored text is the JOINED text of both
fragments (`_merge_locked`: "the text is joined, oldest first") and therefore
re-carries fragment 1's name, while the frame that produced the row carried none
and was judged `floor:shadow:margin:ambient`. **For a merged turn the stored text
is not the text the gate judged**, by construction, and the two censuses have
different populations:

```
gate rows (gated voice FRAMES)      507
  less turn_dropped in the window  - 16   (reason: `empty` 11, `rest:stir` 5)
  = his stored voice turns          491   (+1 web = 492, census 3's denominator)
```

That reconciles exactly, and it is the honest statement of each figure:
**10 is the number of times his speech reached the gate carrying a name; 11 is
the number of stored turns whose text carries one.** A census of "how often does
he use the name" wants the first; a census over `turns` gives the second.

### 1.4 Premises checked, and the two that did NOT reproduce

Checked and reproduced:

- The gate verdict rows are `source='gateway'` with `$.kind='gate'` and carry no
  `$.event` key: **0 of 4,503** all time carry one. Confirmed.
- `trace` is a JSON array, `modes` a JSON object; both unpacked with `json_each`.
  Confirmed.
- `admit=false` on 5 rows in the window. Confirmed, and the cause is named: the
  rest gate.
- `BRAIN_WAKE_NAMES` / `BRAIN_WAKE_ALIASES` absent, so the code defaults are
  live. Confirmed at the running child's environ, which is stronger than the env
  file.
- `GateConfig.all_names` at `gates.py:420-427` is the deduped union and is the
  list to count. Confirmed by import; 8 names.
- `presence` is a `turns.source` value. Confirmed -- and see below, it is
  **declared**, not undeclared.

**Did not reproduce (1): `turns.source='overheard'` is not an all-time zero.**
It has **16 rows**, 2026-09-13 to 2026-09-15, in `session_id='reachy'`. This is
a correction that makes the finding stronger, not weaker: those 16 rows are the
non-zero positive control that proves the writer and the column work, so the
week's zero is a reading rather than a blind instrument. Without them the zero
would have had no control at all.

**Did not reproduce (2): the three gates are NOT all in shadow. The REST gate is
in ENFORCE on the live robot and has refused 5 of his voice turns this week.**
`/home/ryan/.config/hexapod/brain.env:147` is `BRAIN_GATE_REST=enforce`, and the
running brain child's environ carries `BRAIN_GATE_REST=enforce` with
`BRAIN_GATE_FLOOR` and `BRAIN_GATE_PRESENCE` absent (so those two take the
`MODE_SHADOW` code default at `gates.py:435,452`). The `modes` object on all 507
gate rows agrees: `floor shadow, presence shadow, rest enforce`. This contradicts
brief 228's "What exists" ("The three turn gates ... presence, rest and FLOOR,
all in SHADOW: they log their verdict and admit everything"), which step 0's
tree half had recorded as verified from the code defaults ("the three gates
default to `shadow`" -- true of the defaults, false of the robot).

**And the trap that produced it, which is worth more than the correction:** the
`knobs` table still reads `gate.presence|shadow`, `gate.rest|shadow`,
`gate.floor|shadow`. `GateConfig.from_env` reads the ENVIRONMENT, not `knobs`, so
**a census of the gate modes taken from the `knobs` table returns "all three
shadow" and is wrong about the live robot.** The authority is the `modes` object
the gate writes on its own row, or the running child's environ. Anyone sizing the
enforce landing from `knobs` would have the rest gate's five refusals invisible.

Two smaller corrections to the instrument description:

- The `kind='gate'` top-level key list has **eleven** keys, not ten: `$.rest`
  (an object: `w` real, `resting` bool) was missing from the handed-over list and
  is present on 507 of 507 rows.
- 581 rows was quoted for `[2026-10-14, now)`; this window
  `[2026-10-15, 2026-10-22)` holds 507. Both are consistent with 4,503 all time;
  no contradiction, recorded only so the two figures are not read as one.

### 1.5 What step 6's publish read needs that does not exist yet

Recorded here because it is cheaper to write the instrument in step 1 than to
discover in step 6 that the before-column is empty:

1. **The floor score's detail is not persisted** (1.2b). No `A`, `theta`,
   `margin`, `n_present`, `gaze` or classifier verdict on any gate row, so
   "what the gates saw" is answerable only at the coarsest grain, and there is
   no before-distribution for the 488 solo turns 228 re-routes.
2. **The overheard count has no before.** `turns.source='overheard'` is 0 in the
   week and 0 for every week since 2026-09-15, so "the overheard count while
   CLOSED against the week before" (step 6) has a zero on the left-hand side by
   construction. The comparison that CAN be made is against the gates' own
   would-drop counts in this section (floor 1, presence 52 of 507 in the week).
3. **Opener 1 needs its token on the row** (1.3a(i)): name versus `robot`, or
   the 5.4x widening is unattributable after the fact.
4. **The merge exemption** (1.2a): whatever step 1 writes for "a turn already in
   flight" is driven against a brain-side merge, not only a
   `supersedes_run_id` continuation, because the live record's one would-drop of
   the week is exactly that case.


---

## 2. Step 0, gx10-2's half: the tree, read against the brief

Every premise in the brief's "What exists" re-read against this tree at
`cf29be92`. Four did not reproduce, and two of the four changed what step 1
had to build.

### 2.1 The premises that reproduce as written

`gates.py:251`, `:672`, `:747` (the solo bypass's three comment sites),
`FloorScore.solo` at `:1261`, `GateConfig.all_names` at `:420-427`,
`engine.py:775-787` (a gate DROP writes a `turn_dropped` ledger row and stores
no `turns` row), `engine.py:1480`'s `overheard` writer, the ADDRESSED floor
0.9 and RESPONSE 0.8, and `ADDRESSED_SUPPRESSING = {room, other_person, self}`
omitting `robot` -- the one-way rule built as data so a near-certain "talking
to the robot" cannot change anything by construction.

### 2.2 The four that did not reproduce

1. **`engine.py:532-533`, the bypass's cited reason, is a function signature's
   defaults.** It is cited from THREE code sites (`why.py:245`,
   `gates.py:672`, `:747`) and twice in the brief, and every one was
   re-emitted from memory. The sentence quoted ("fail-open means SOLO means
   respond") is RRRobot's `_floor_gate`. **All three code sites are
   re-pointed in this landing** at the pinned thing -- `n_present_from`'s own
   docstring, which carries the rule and sits beside the `return 1` -- rather
   than at a fourth line number (167's lesson: the repair for a stale citation
   is a NAME, never another number).
2. **"The live name list with no env override" is false.** `gates.py:439`
   reads `BRAIN_WAKE_NAMES`. `DEFAULT_WAKE_NAMES = ("Reggie", "Reachy")` does
   reproduce, and the live VALUE is gx10-1's to read from the child's environ.
   The fixtures therefore carry Reggie, the name that IS live and that the
   brief's prose never mentioned.
3. **Four of the brief's five dismissal phrases do not match.** Driven against
   the real `TOLD_SILENT_RE`, only `not now` of "not now / I'm busy / quiet /
   stop / later" is a dismissal; the live list is seven phrases. This is in
   the brief's own 12:07Z amendment because it was found before the build.
   **`I'm busy`, `quiet`, `stop` and `later` are NOT added** (section 3.5).
4. **The 15-minute withdrawal had no owner that could own it.**
   `Moment.withdraw(who, *, for_s)` (`moment.py:1445`) is per person with an
   explicit window and had NO production caller: followed across `brain/src`
   and `mind/src`, the only other `_withdraw` hits are the tool registry's and
   the only caller is `tests/rules/test_social_moment.py`. So design 3.3's
   `withdrawn` openness was **unreachable in production on either box**, which
   is recorded as an untested rule rather than as a built one. The told-silent
   damper cannot be the owner: it is a GLOBAL scalar with a half-life and "no
   person and no act in it" in its own words (`decide.py:622`).

### 2.3 The step-0 finding that changed step 1's shape: the console has no social surface

`/health.social` exists (`app.py:6176` -> `social_health`). The CONSOLE does
not: the whole console tree carries zero `social` references apart from one
comment at `api.py:2429`, `overview_views.STATE_KEYS` is `room_now`, `mute`,
`rest`, `body_pose` and nine `mind.*` keys, and `LEDGER_SOURCE` is
`"perception"` alone. So the brief's "published on `/health.social` and as a
console badge" was half-built, and -- the part that matters -- **that read is a
key WHITELIST**, so `state.social.addressing` would have been invisible to the
whole page while the badge published `null` with a reason that was false. The
same fault family this repo has recorded twice from the other side. Step 1 adds
the key and the badge together, and its arm asserts the ROUTE's answer rather
than the store (section 4.3).

---

## 3. Step 1: the addressing state, in the floor gate's place

### 3.1 The module, and why it owns no clock and no store

`brain/src/brain/social/addressing.py` (new, 641 lines). The state, its
transitions and their reasons, as a pure function of facts the caller reads:
no IO, no clock, no model call. The gate fetches (the wake list, the roster's
freshness word, whether the turn is a continuation) and writes what came back;
the decisions are here.

That split is the reason step 5's table is 55 arms that need no engine: a suite
which can only reach a transition through `RunEngine.submit` tests the engine
on every arm and the transition on none of them.

| thing | where |
|---|---|
| the states, reasons, verdict words, row fields | `social/rows.py` (section 3.2) |
| the state machine | `social/addressing.py` |
| the gate | `GateStack._addressing`, after `_floor`, mode `addressing_mode` |
| the transition row | `source='social'`, `event='social.addressing'` |
| the state row | `state.social.addressing`, sole writer `_addressing_save` |
| the badge | `/health.social.addressing` and `quiet.*` on the console overview |

**The gate runs AFTER the floor gate, not instead of it, and that is
deliberate.** The floor gate keeps running in shadow and keeps writing its
verdict and (now) its numbers, so step 2's agreement rate between the decision
engine and the state has both sides on every turn. A `Ruling(drop=False)` falls
through, so the floor gate can only ever drop a turn EARLIER than the state --
it can no longer admit one the state would overhear, which is what "the solo
bypass removed" means in practice (section 3.4).

### 3.2 The vocabulary, and one deviation recorded

Declared in `social/rows.py` and not `brain/row_keys.py`, which is a
**deviation from the brief's "declared in `row_keys`"**. Every `social.*` row
in the brain is declared in `social/rows.py` (`OPENNESS_ROW`,
`MOMENT_FOCUS_KEYS`, `GAZE_POLICY_KEYS`); `brain/row_keys.py` carries the
perception mirror plus the body and health surfaces. Splitting one layer's rows
across two modules is the two-spellings fault with no misspelling in it, so the
layer's own module wins and the brief's intent -- a DECLARED row rather than a
dict typed at the writer -- is met. The one thing that did go in
`brain/row_keys.py` is `SWALLOWED_SITE_GATE_ADDRESSING`, beside its three
siblings, because that is where the swallow sites live and they are asserted
EQUAL by `test_swallowed_exception.py`.

Three states (`closed`, `opening`, `open`), eleven reasons (six openers:
`name`, `arrival`, `wake`, `addressed`, `reply`, `remark`; five closes:
`decay`, `dismissal`, `departure`, `mute`, `silence`), five verdict words
(`in_flight`, `open`, `closed`, `overheard`, `cannot_tell`). Reasons and
verdict words are SEPARATE vocabularies: a reason is why the state changed, a
`why` is why one utterance was admitted, and the common case -- an utterance
admitted inside an open conversation -- changes no state and writes no row.
Reading that as a transition reason would invent an event per turn.

`addressed` is opener 4's and is **declared and unreachable** until step 3
wires it; `test_OPENER_4_IS_DECLARED_AND_UNREACHABLE_UNTIL_STEP_3_WIRES_IT`
drives every entry point and asserts the eleventh reason is not produced, so
the vocabulary cannot grow in silence and step 3's landing is the thing that
makes that arm red.

### 3.3 Opener 1 carries its token, because `robot` is ordinary English

The live wake list plus `robot`, matched by the gate's own word-boundary
pattern (imported, not re-typed: `preachy`, `reachyness`, `robotic` and
`robotics` must not hit, and each is an arm). The matched TOKEN is on the state
and on the row, because the census put `\brobot\b` in 48 of 492 of his turns
against the name's 11 -- a 5.4x widening of what opens a conversation, and a
boolean `name_hit` would have made the two unreadable apart for ever after.

### 3.4 The solo bypass: what "removed" means, and what was kept

The arithmetic in `floor_score` and `n_present_from` is **untouched**. What
moved is the AUTHORITY: for a `voice` turn the state decides, and it never
reads `n_present` at all. It reads the roster's own four-state word from
`room_age` -- `fresh`, `stale`, `no-row`, `no-ts` -- and:

* `fresh` -> the state decides (and in a closed conversation, overhears);
* `stale` / `no-row` / `no-ts` -> **admit**, with `cannot_tell:<word>` as the
  verdict and the word on the gate row.

So `engine.py`'s reason for the bypass is kept in full ("the floor gate must
never mute a one-on-one chat over a dead perception file") and what is taken
away is the invisible 1 it rode on. A fail-open whose cause is on the row is a
different act from one that happens because a default was 1. **And a blind
reading opens nothing**: it admits the utterance without opening a
conversation, or one unreadable tick would admit everything after it.

Deleting `FloorScore.solo` outright was considered and rejected: it is the
ported record of RRRobot's gradient, it still produces `floor:solo` when the
floor gate alone is enforced, and removing it would delete a port's record
while changing nothing the robot does. The brief's "removed" is implemented as
"cannot decide", with the three stale comments re-pointed and the behaviour
proved by the reverse-apply pair in section 4.2.

### 3.5 The dismissal, and the widening that was NOT taken

The live seven phrases, driven through the real `TOLD_SILENT_RE` rather than a
list typed into a test -- which is what found the brief's error. A hit closes
the conversation, ADMITS the utterance (it is his turn and belongs in his
transcript; what it buys is the withdrawal, not a deletion) and calls
`Moment.withdraw(who, for_s=900)` through the gate's new `withdraw` binding --
**the first production caller that method has ever had**, wired late-bound
from `Brain` so a box with `BRAIN_SOCIAL_MOMENT=0` has no reference to an
object that never exists.

`I'm busy`, `quiet`, `stop` and `later` are **not** added, and
`test_THE_FOUR_PHRASES_THE_BRIEF_INVENTED_ARE_NOT_DISMISSALS` is what keeps
that a decision rather than a drift: each hit now buys fifteen minutes of
withdrawn bids, so admitting bare `stop` would make "stop the music" a
dismissal -- a change to how his own sentences silence the robot, which is
RYAN-DECISIONS 98 and his to make.

### 3.6 The merge the floor gate could not see

The brief's point 5a asks that the in-flight exemption cover a brain-side
MERGE and not only a `supersedes_run_id` continuation, because the week's one
would-be floor drop was the continuation fragment of an utterance he had
addressed BY NAME 1.8 s earlier, and `_merge_locked` sets that field AFTER the
gate runs (`floor:continuation` 0 against 80 merges).

**The state fixes it by construction and no exemption is needed**: the fragment
arrives while the state is already OPEN, so it is admitted for the right
reason. `test_THE_FRAGMENT_OF_A_NAMED_UTTERANCE_IS_ADMITTED_BY_THE_STATE`
drives exactly that sequence with its real 1.814 s gap. The
`supersedes_run_id` short-circuit is kept as the cheap thing it is, and it
admits WITHOUT touching the state, so a continuation cannot open a
conversation either.

### 3.7 What a restart does, and what the row carries

A restart lands on CLOSED, always: the gate builds `closed()` in `__init__` and
does **not** read the row back. A persisted OPEN would outlive the process that
earned it and answer the first thing said in an empty room hours later -- the
stale-status family, where a `state` row answers "what is it now" and a
restarted brain's now holds no conversation. `from_row` exists for a reader
that asks for the row's own state (the console, a test) and is total over a
malformed row, because it is read inside a gate that must fail open.

`since` is 0.0 at boot and not a clock read: `LoopClock.now()` is the running
loop's and there is no loop in `__init__`. It raised there, which is how this
was found rather than at the first turn; 0.0 on a CLOSED state reads as "this
process has never been in any other state", which is exactly true.

The transition row carries `from`, `to`, `reason`, `who`, `token`, `chars`
(a LENGTH; there is no text field to forget), the roster word and the overheard
count. The count rides the transition that CLEARS it, or "how many did it miss
before this opened" exists nowhere -- the state's own field is already 0 by the
time anybody reads the row.

### 3.8 The gate row now carries the numbers it always built

From the census's own ask (step 6 had no before-distribution): `Ruling.detail`
was built and never persisted, so eight days of shadow rows carry a verdict
with none of the floor's numbers behind it. The details are threaded through
`_decide` like `trace` and `seen` -- not stashed on `self`, because `decide` is
a coroutine and a field would put one turn's numbers on another turn's row --
and `_record` writes `detail` ALWAYS, `{}` when no gate computed one, so a
reader can tell "this gate did not run" from "the key was never written".
`modes` gains `addressing`.

### 3.9 The one gate that ships in `enforce`

`addressing_mode` defaults to `MODE_ENFORCE` (`BRAIN_GATE_ADDRESSING`). The
other three default to `shadow` because enforcing them changes how the robot
treats its user and when that starts is Ryan's to throw; this one is the
opposite case -- he asked for the behaviour (RYAN-DECISIONS 94) and a shadow
addressing gate is indistinguishable from today, so shipping it in shadow would
land the whole of 228 as a no-op wearing a feature's name. The way back is one
word in `brain.env`, named in the config's own comment, and
`test_THE_LIVE_DEFAULT_IS_ENFORCE_AND_THE_WAY_BACK_IS_ONE_WORD` pins the
default, the two knob values and the typo case (an unreadable value is the
default, not an error).

---

## 4. Step 5: the tests, and the three things they caught

`tests/rules/test_social_addressing.py`, 72 arms (55 pure, 17 wired), plus
`test_the_addressing_gate_fails_open_and_says_which_exception` in
`tests/rules/test_brain_swallow_sites.py`.

### 4.1 Eleven harnesses now pin the mode, which is 195's lesson applied

Adding an enforcing gate to the live default stack turned **50 arms red across
13 files** on the first run -- every one an arm about another gate, or about the
record, driving an unnamed `voice` turn that is now overheard. Each harness
that is about another gate pins `addressing_mode=MODE_OFF` with the reason in
its own comment: an arm that drives a mode-selected feature pins its mode, or
its coverage is a property of whatever the tree currently defaults to.

`tests/rules/test_turn_integration.py` is the exception and keeps a bare
`GateConfig()`, because it is the suite's only reading of the LIVE
configuration: its trace assertion is now four gates, its `modes` assertion
carries `addressing: enforce` (so a default flipped by accident reds that line
and nothing else), and it opens its conversation through `step_wake` -- the
production path a touch takes -- rather than by assigning the state, which is
171's boundary-fixture lesson.

### 4.2 The reverse-apply pair: the live behaviour his ask is about

The arm the landing rests on. One fixture, one knob apart:

| arm | gate | his words | outcome |
|---|---|---|---|
| `test_THE_PRE_228_GATE_ANSWERS_AN_UTTERANCE_NOBODY_ADDRESSED_TO_IT` | `addressing=off`, `floor=enforce` | "did you see the game last night" in a one-person room | **answered**: `RUN_NOW`, one model call, stored as an ordinary `voice` turn |
| `test_THE_SAME_UTTERANCE_IS_OVERHEARD_ONCE_THE_GATE_ENFORCES` | `addressing=enforce` | the same sentence | **overheard**: `DROPPED`, zero model calls, one `turns.source='overheard'` row |

The first arm is the robot as it runs today, and without it the suite would
show only that a regression is caught, never that the fault was ever there.

### 4.3 The arm that asserts the route's answer and not the store

`test_THE_BADGE_REACHES_THE_CONSOLE_ROUTES_OWN_ANSWER` drives three turns
through the engine and then calls `overview_views.overview(store)`, asserting
`quiet.addressing`, `quiet.addressed_by` and `quiet.overheard_since_open` and
that none of the three is in `absent`. Written that way because of section
2.3: an arm that asserted the store would have passed with the badge
publishing `null` and a reason that was false. Its sibling asserts the
before-first-turn state, where all three go null **with one cause named on all
three**, since no row means no state, no person and no count -- and a 0 count
there would be a reading nobody wrote.

### 4.4 The mutation audit: four mutants, four named arms

Run against the state machine with the file snapshotted and restored
byte-identical (sha256 equal before and after, baseline green after the
restore, `.pyc` dropped and the mtime pushed forward on every write so no
mutant ran the previous compile):

| mutant | arms red | the arm written for it |
|---|---|---|
| the overheard drop admits instead | 10 | `test_A_CLOSED_CONVERSATION_OVERHEARS_THE_ROOM_AND_ANSWERS_NOTHING` |
| a fresh roster counts as cannot-tell | 13 | `test_A_FRESH_ROSTER_IS_NOT_A_BLIND_ONE` |
| the token is dropped from the state | 8 | `test_OPENER_1_..._PUTS_ITS_TOKEN_ON_THE_ROW` (6 cases) |
| the engaged edge becomes exclusive | **1** | `test_A_LEVEL_AT_THE_EDGE_IS_STILL_ENGAGED_AND_AN_ABSENT_ONE_CLOSES_NOTHING` |

The last one is the one worth recording: a single arm catches it, and it is the
arm written for exactly that reason -- the edge is `>=` at `band()`, and
`FOCUS_LOOK_FULL` is a credit of exactly `FOCUS_FOLLOW_F`, so an exclusive
comparison here would close the conversation one look had just opened.

### 4.5 My own faults, in the order they were caught

1. **The boot clock read raised.** `closed(self.clock.now())` in `__init__`:
   `LoopClock.now()` needs a running loop and there is none at construction.
   Caught by the first import of the stack, not by a test.
2. **Four `turns.source` expectations were wrong**, written as `None` where a
   voice turn stores `'voice'`. My expectations, caught by the arms.
3. **A module-level `pytestmark = pytest.mark.asyncio` written mid-file**
   applies to the whole FILE, so all 55 pure arms were marked as coroutines
   and pytest warned 55 times. The mark is now on the ten async arms
   individually, and the file says why.
4. **Three new `absent` reasons were missing on the no-row path**, which the
   console contract's own "every null carries its reason" arm caught.

---

## 5. Owed, and what step 6 can read

* **Steps 2, 3 and 4 are not built.** Step 2 (the engine's two one-sided
  consumers), step 3 (opener 4, the no-name opener, ON) and step 4 (the reply
  window at the two sites the robot speaks first) follow this landing.
  `addressed` is declared and unreachable until step 3; `spoke_at` and
  `REPLY_WINDOW_S` are in place and have no production caller until step 4,
  recorded here as untested rules rather than built ones.
* **Nothing here is live.** The three audit rows say IN THE TREE, NOT YET LIVE;
  gx10-1 holds the robot, publishes, and reads the first day (step 6).
* **The publish read has its instruments now**: transitions by reason with
  their tokens, the overheard count on the open that clears it, the roster word
  on every blind admission, the floor's numbers on the gate row, and the four
  modes beside them.
* **This box's receipt skip set, named**, since a suite count travels as passed
  plus skipped with the skip set named: 14 skips, 10 in
  `tests/rules/test_sev_speech_onset.py`, 1 in `tests/rules/test_perception_faces.py:618`
  and 1 at `tests/rules/test_perception_sev.py:81` (all cv2 overlay), 1 at
  `tests/deploy/test_d9d10_records.py:936` and 1 at
  `tests/rules/test_align_head_candidate.py:64`. That last one reports
  `tokenizers: 5 declared, 4 resolved, 1 skipped by name on this box`; gx10-1's
  same line reads 2 resolved and 3 skipped, so **the declared set's
  intersection across the two boxes is ONE repo** -- the serving checkpoint,
  which neither box will sweep -- and four of five are checked on exactly one
  box. No single receipt on either box has ever certified that assertion for
  the declared set, which is a standing property of the pair and a candidate
  behind 251, not a finding of this landing.
