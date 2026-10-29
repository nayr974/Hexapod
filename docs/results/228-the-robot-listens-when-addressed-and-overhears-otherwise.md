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
* **RETENSED 2026-10-22 22:0xZ: step 1 IS live.** It was published and
  restarted into at 17:34:02Z and the first read is section 6; the three audit
  rows' IN THE TREE, NOT YET LIVE was true when written. Section 6 is 4 h 18 m,
  not a day.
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

---

## 6. Step 6, the first read: 2 of 9 reasons can fire, and the half that can is green

**Measured on gx10-1, 2026-10-22 21:49-22:05Z**, over the window
`[2026-10-22T17:34:02Z, 21:58Z)` -- the brain's own
`ActiveEnterTimestamp` under `systemctl --user` (system scope reports both
units `inactive` with `MainPID=0`; the user scope is the live one) to the last
gate row read. **4 h 18 m. There is no first DAY yet** and nothing below is
called one.

**VERDICT: the landing did not make the robot deaf -- the addressing gate
admitted 24 of 24 gated voice turns in `enforce` and refused 0 of 24 -- but
only 2 of the brief's 9 transition reasons have a production caller at all, so
7 of 9 are ABSENT BY MISSING PRODUCER and not by a zero, and the one measured
exposure of a missing producer is a 2 h 45 m 48 s hard mute that the addressing
state held OPEN straight through, because the mute close has no caller.**

### 6.1 The producer census, taken BEFORE any data was read

The state can move through exactly two code paths:
`turn/gates.py:1871` (`closed()` at boot) and `:2570` (the result of
`step_voice`). `grep -rn '\.addressing\s*=' brain/src perception/src body/src
mind/src` returns those two lines and nothing else, and `step_voice` has one
caller, `gates.py:2554`, inside `_addressing`, which runs **only on a
`trigger='voice'` turn**. So every reason the brief names is reachable only
from a voice turn, and the four other entry points the module exports are
unreachable:

| step 6 asks for | producer | verdict |
|---|---|---|
| opens by **name** (opener 1) | `social/addressing.py:322-332` <- `gates.py:2554` | **LIVE** |
| closes by **dismissal** | `addressing.py:334-343` <- `step_voice` | **LIVE** (regex only; the live seven) |
| `overheard` while CLOSED | `addressing.py:389-395` <- `step_voice` | **LIVE**, fired 0 times |
| opens by **arrival** (opener 2) | `step_arrival` `addressing.py:398` | **ABSENT** -- callers: tests only |
| opens by **touch/console** (opener 3) | `step_wake` `addressing.py:413` | **ABSENT** -- callers: tests only |
| opens by **opener 4** | `ADDRESSING_BY_ADDRESSED` `social/rows.py:451` | **ABSENT** -- declared, never produced (step 3 unbuilt, as 5 records) |
| closes by **decay** | `step_tick` `addressing.py:490` | **ABSENT** -- no caller |
| closes by **departure** | `step_tick` `addressing.py:478` | **ABSENT** -- no caller |
| closes by **mute** | `step_tick` `addressing.py:476` | **ABSENT** -- no caller |
| closes by **silence** | `step_tick:482` and `step_voice`'s past-window arm `addressing.py:364` | **ABSENT, doubly** -- the second needs OPENING, which only the callerless entry points reach |
| opens by **reply** / **remark** | `addressing.py:355` / `:446` | **ABSENT** -- reachable only from OPENING |
| the **reply window** | `REPLY_WINDOW_S` / `spoke_at` | **ABSENT** (as 5 records) |

Section 5 recorded one of these seven -- the reply window's, step 4's -- and
section 3 reads as if openers 2 and 3 and the three `step_tick` closes were
wired ("opener 2 takes its person from the wake; opener 3 is the touch"). That
is **true of the module and not of the wiring**. The practical consequence in
the live system: **once OPEN, the state returns to CLOSED only on one of the
seven `TOLD_SILENT_RE` phrases or a brain restart.** The failure is in the safe
direction -- OPEN admits -- but it inverts the brief's 2.5: overheard speech is
unanswered only until the first name, after which the robot answers the room
indefinitely.

**Who should rule what this is:** openers 2 and 3 and the decay, departure and
mute closes are built, tested and unreachable, and no step owns their wiring.
Step 2 covers the engine's consumers, step 3 opener 4, step 4 the reply window;
none of them calls `step_arrival`, `step_wake` or `step_tick`. That is either
step 1 unfinished or a new slice, and it is the planning session's call.

### 6.2 The rows, with the denominator in every sentence

Keys taken from the writer, not guessed: `source='social'`
(`social/rows.py:19`), `$.event='social.addressing'` (`:428-429`), written at
`gates.py:2623-2648`, fields from `Transition.as_row` (`addressing.py:186-196`).

**2 transition rows in the window, and 2 in the whole store, all time:**

| `$.ts` | from -> to | reason | token | chars | roster |
|---|---|---|---|---|---|
| 2026-10-22T17:39:33.862Z | closed -> open | `name` | `robot` | 10 | fresh |
| 2026-10-22T17:54:26.135Z | open -> open | `name` | `robot` | 24 | fresh |

* **Opens by reason: `name` 2 of 2.** arrival 0, touch 0, opener 4 0 -- all
  ABSENT per 6.1, not zero.
* **Closes by reason: 0 of 2 transitions.** Dismissal is LIVE and fired 0
  times: no `TOLD_SILENT_RE` phrase in the window's 24 turns. The other four
  closes are ABSENT.
* **Gate rows: 24 in the window** (`source='gateway'`, `$.kind='gate'`,
  `gates.py:2651-2712`). `modes.addressing='enforce'` on **24 of 24**;
  `admit=1` on **24 of 24**; `$.detail.addressing.why` is `open` on 22 and
  `name` on 2. No `overheard`, no `cannot_tell`, no `in_flight`, no fail-open.
* **`$.detail.addressing` is present on 24 of 24 gate rows** beside
  `$.detail.floor` on 24 of 24, so 1.5's instrument requirement is live.
* **Voice turns stored as `overheard` while CLOSED: 0, out of 0 exposures.**
  The state was CLOSED for the window's first 5 m 31 s and **no voice turn
  arrived in that span** -- the window's first gate row IS the one that carried
  `robot`. `turns.source='overheard'` is 0 rows in the window; all time it is
  16, dated 2026-09-13/14/15, `bench/08`'s, exactly as 1.1 states.
* **Opener 1's token is on the row** (1.5 item 3): `robot` on 2 of 2, so the
  5.4x widening is attributable. Both live opens were `robot` and neither was a
  name.

**This is not an absence of people.** In the same window the subject moved:
**132 `person.enter` and 89 `person.leave`** rows (perception ledger), 5
mute-state changes, and 24 voice turns spread across all 5 clock hours. Opener
2 had 132 chances and fired 0; the departure close had 89 and fired 0. A
producer absence with a moving control is a measurement; a quiet night is not.

**The comparison 1.5 and the brief's amendment (6) rule** -- against the gates'
own would-drop counts, never against an `overheard` left-hand side that is a
structural zero: floor **1 of 502**, presence **52 of 507**, addressing's
enforced drops in this window **0 of 24**.

**1.2's presence figure is re-confirmed, and the reading that doubted it was
the narrower one.** This read's first pass censused the `presence:shadow:`
prefix and reported 51 of 507 against 1.2's 52, and flagged it rather than
asserting the record wrong -- correctly, because re-running 1.2's own query on
the same bound gives `presence:present` 408, `presence:shadow:empty-room`
**52**, `presence:recent-presence-grace` 33, `presence:camera-dark` 12,
`presence:daemon-stale` 2, which sum to exactly 507. **52 of 507 stands** and
the brief's amendment (4) needs no change.

### 6.3 The safety question, answered

**No, the landing did not make the robot deaf to him.** 0 of 24 voice turns
were refused or stored as `overheard`; 22 of 24 were admitted on `why='open'`
-- answered *without* a name, which is the feature working -- and 2 of 24 on
`why='name'`. One distinct speaker label on 24 of 24.

**And the denominator is small, which is said here and not buried:** 24 voice
turns over 4 h 18 m against the baseline week's 507 gate rows (about 72 a day).
It covers one speaker, one room, and a state that was OPEN for all but 5 m 31 s
of it. **Not one CLOSED-state utterance occurred**, so
`addressing.py:389-395` -- the arm that could make him deaf -- **has never
executed in production: 0 exposures of 24.** A green over 0 exposures of the
dangerous path is a green about the admitting path only.

### 6.4 The OPEN state: what closes it, and why nothing has

`since` decodes to **17:54:26.135Z** (6.5a), so the state has been OPEN
**4 h 04 m** continuously, first opened 17:39:33.862Z.

**The decay was meant to close it and has no caller** -- and, read at its own
condition before judging, *it would not have fired anyway*:
`addressing.py:484-490` closes on `state.open and best_f is not None and
follow_f is not None and best_f < follow_f`, and live
`/health.social.moment.best_f` is **0.7899** (`best_who=id:Ryan`,
`openness="engaged"`) against `FOCUS_FOLLOW_F` **0.6** (`social/rows.py:569`).
0.79 >= 0.6, so the decay's absence is **un-exposed**.

**The mute close's absence is exposed, and measured.** The mute was engaged
**18:48:58.096Z -> 21:34:46.727Z, 2 h 45 m 48 s**, and the addressing state was
`open` throughout. Writers, both derived at source: `source='console'` with
`$.action in ('mute','unmute')` (the console API's request-aware ledger,
`mute.py:229-231`) gives 2 rows; `$.event='body.gesture'` (`row_keys.py:3025`,
writer `gesture.py:434`, `source='gateway'` per `telemetry.py:138`) gives 3
fires. Merged: `17:39:30.795Z console:unmute`, `18:09:11.376Z head_tap
muted=1`, `18:09:15.582Z head_tap muted=0`, `18:48:58.096Z console:mute`,
`21:34:46.727Z head_tap muted=0`; `state.mute` is `false` with
`updated_at=21:34:46.727Z`, consistent.

**Neither mute instrument is a census on its own, and this is a one-line
cause:** `app.py:2647` builds `MuteSwitch.for_hub` with **no `ledger=`**, so a
gesture-driven change writes no `mute`/`unmute` row (only the `body.gesture`
row, which carries `muted`), while the console row misses gesture changes.
Merged they are complete; either alone undercounts, and the console row alone
would have reported 2 changes where there were 5.

**Step 6's mute item is Ryan's word and stays his** (RYAN-DECISIONS 94). The
sizing figure to hand him: **5 mute-state changes in 4 h 18 m** (3 head taps, 2
console) against 12 head taps and 87 console mute/unmute rows in the baseline
week. **He has not stopped touching it.**

### 6.5 Three publish-surface faults, each verified at source

All three are on fields this landing added to `/health`, none touches the
decision path, and all three are the same family as 7.6's subject mismatch --
a correct field under a name that answers the adjacent question.

**(a) `since` is a boot-relative `CLOCK_MONOTONIC` stamp published under a name
that reads as an age, with no declared unit and no consumer.**
`addressing.py:127` writes it from `now`, which is `gates.py:1958
self.clock.now()` -> `clock.py:36-40 LoopClock.now =
asyncio.get_running_loop().time()`, i.e. monotonic; `app.py:5895` publishes it
raw via `**state.as_row()`. Decoded against this box's boot
(`/proc/uptime`, boot `2026-10-22T08:16:26.689Z`): `34679.447670213` ->
**17:54:26.137Z**, which is the second transition row's own `$.ts` to 2 ms --
an independent confirmation, not arithmetic alone. **Read as an age it says the
conversation opened at 12:23:28Z, 5 h 10 m before the process started.** That
is the shape that passes a glance. `since` has no reader: `grep` finds the
writer (`:127`), `from_row` (`:622`) and one test
(`test_social_addressing.py:562`); the console badge
(`console/overview_views.py:504-519`) reads `state`, `who` and `overheard` and
not `since`. It needs the wall epoch, or an `open_for_s` derived at publish
time, or a declared unit in the key's name.

**(b) `/health.social.addressing.window_left_s` is computed across two clocks
and will publish `0.0` -- "the window ran out" -- for a window with the full
20.0 s left.** `app.py:5895` calls `state.window_left(time.time())` (wall
epoch); `window_left` (`addressing.py:149-151`) computes `self.spoke_at +
REPLY_WINDOW_S - now` with `spoke_at` monotonic; `max(0.0, ...)` floors the
~-1.79e9 result at 0.0. The gate's own detail at `gates.py:2579` passes the
monotonic `now` and is correct, so **one field name means two different things
on two surfaces.** Demonstrated against the real module:
`window_left(monotonic) = 20.0`, `window_left(time.time()) = 0.0`. And
`addressing.py:142-148`'s docstring is explicit that "0.0 means the window ran
out ... None means the robot has not spoken" and names that collapse as "the
fault 242 took out of the openness row's `why`" -- **the surface reintroduces
the exact collapse the module documents avoiding.** Latent, 0 exposures:
`spoke_at` is null, the state has never been OPENING (0 of 24 gate rows, 0 of 2
transitions), and nothing can set it until step 4 lands a `step_robot_spoke`
caller. **The pin is a green-first arm:**
`tests/rules/test_social_addressing.py:1086` asserts `block["window_left_s"] is
None`, which is the one branch the clock mix cannot reach, and `:1087` asserts
the key set; no arm drives the surface with `spoke_at` set.

**(c) The published `wake_names` is about a narrower subject than the matcher,
which is why `token=robot` appears beside a `wake_names` without `robot` in
it.** `robot` is not matched by a separate path: the matcher is one list, built
at **`gates.py:2546`** as `names = (*self.config.all_names,
rows_mod.ADDRESSING_ROBOT_TOKEN)` and handed to `name_token`
(`addressing.py:239-245`, which imports `turn.gates.name_pattern` rather than
re-typing the regex). `all_names` (`gates.py:437-447`) is `wake_names` union
`wake_aliases`, lowercased and deduped. What `/health.gates.wake_names`
publishes (`app.py:6116`) is `list(self.gates.config.wake_names)` -- **the
canonical names alone** -- so the published field understates the live matcher
by the seeded ASR aliases (`SEEDED_WAKE_ALIASES`, `gates.py:167-171`, from
`turn.fixups.MISHEARD_AS_REACHY`) **and** by `robot`. Live env sets neither
`BRAIN_WAKE_NAMES` nor `BRAIN_WAKE_ALIASES`, so both are at their defaults.
3.3 did add `robot` to opener 1 as the brief asks; what it did not do is widen
the field that publishes *what opens a conversation*. **Both live opens matched
`robot`, so the field a reader would consult to explain them does not contain
the value that caused them.**

### 6.6 The suite, and what its green does not pin

The 14 test files `d7cd75a9` touched, run read-only from a throwaway cwd
against the live venv with `PYTHONPATH` over all four src dirs and
`-p no:cacheprovider -rs`: **550 passed + 0 skipped, exit 0, the skip set
EMPTY** (`-rs` printed no skip section). Per file:
`tests/rules/test_social_addressing.py` 72 + 0, `test_gates.py` 161 + 0,
`tests/test_health_social_block.py` 9 + 0, `test_turn_integration.py` 5 + 0.
Repo clean and HEAD unmoved after the run. One line in that output is **not** a
pytest skip and must not be read as one: `tokenizers: 5 declared, 2 resolved, 3
skipped by name on this box` is the conftest's tokenizer-resolution note, and 0
tests were skipped for it.

**What the green does and does not pin:** 72 of those arms drive
`step_arrival`, `step_wake`, `step_robot_spoke` and `step_tick` -- every one a
function with no production caller. So 550 green prove the module's arithmetic
right and say **nothing** about whether 7 of 9 reasons can ever run. This is
the green-first shape at module scope: the tests and the diff both look
correct, and the hole is in the wiring neither of them mentions.

### 6.7 Owed, after this read

1. **Step 6 cannot be completed as written until steps 2, 3 and 4 land.**
   Opener 4's false-open count needs step 3; the reply window and the
   `silence`/`reply`/`remark` closes need step 4; the second-person admission
   arm needs step 2 -- and in OPEN, `addressing.py:345-346` currently admits
   *any* speaker with no comparison against `state.who`, which is step 2's job
   and is **owed, not a defect**. The window could not have exposed it: 1
   distinct speaker on 24 of 24 turns, **0 exposures of 24**, so a later
   reading of "enforcing, nothing overheard" will still be true with that hole
   open.
2. **The unwired entry points need a ruling** (6.1): step 1 unfinished, or a
   new slice.
3. **A real first-day read needs a close path to exist.** At about 72 voice
   turns a day, 24 h would cover CLOSED-state utterances and decay closes --
   but only once something can close the state, which today means a dismissal
   phrase or a restart. **Re-reading before a close path lands would measure
   the same 2 reasons again.**
4. **The three publish-surface fixes** (6.5), one line each.
5. **Ryan's word on the mute** (RYAN-DECISIONS 94), with 6.4's sizing figure.

---

## 7. Step 1b: the four producers wired, and the two that were not what they looked like

Box: **gx10-2**, on the planning session's ruling of 2026-10-22 22:07Z, built
on gx10-1's step 6 read (§6). Ordered after 255 step 1's receipt and before
254.

### 7.1 What was actually missing: callers, not functions

§6.1's census is confirmed here and it is the whole of the diagnosis. The five
transition functions were written, tested and correct. Four of them had no
production caller, so the state machine had one entrance and one exit:
`step_voice` from the gate, and a dismissal phrase or a restart out.

**THE SUITE THAT SHIPPED IT WAS GREEN ON ALL FIVE.** It drove the functions
directly. That is why every test added here drives the CALLER with the EVENT
-- a wake row through `MindLoop.tick_presence`, a scene through the moment
task's tick, a `web` turn through `GateStack.decide` -- and asserts the state
afterwards. A test in this slice that called `step_arrival` would be the
defect reproduced in the test suite, which is the shape §6.6 names.

The pin is `test_EVERY_TRANSITION_FUNCTION_HAS_A_PRODUCTION_CALLER_OR_A_WRITTEN_REASON`:
an AST scan over `brain/src` asserting every `step_*` is called from outside
its own module. A sixth arriving unwired reds there rather than shipping.

### 7.2 The one refactor, and why it is load-bearing

The tail of `_addressing` -- set the state, write the transition row, honour a
withdrawal, save -- is now `GateStack._addressing_apply(step)`. It was inline
with one producer; step 1b adds four, and four copies of that tail are four
places for the withdrawal to be forgotten. Extracting it is what let the three
new producers be three short methods with nothing to get wrong.

### 7.3 Opener 2 fires on the GREETING, not on the wake

`step_arrival` is called from `MindLoop.tick_presence`, at the point the
arrival wake is submitted and **only when `run_id is not None`**.

This is a second callable beside the existing `arrival_wake`, not a second job
for it, and the two fire at different moments on purpose. `arrival_wake` fires
on the wake EXISTING, because the rest scalar should stir the moment
perception sees somebody. Opener 2 is "somebody arrived **and the robot greets
them**", and a wake the name-ask refuses is consumed without a word being
said. One callable doing both would open a conversation the robot never
started -- and before this slice that state could only be closed by a
dismissal phrase or a restart, so the bug would have been strictly worse than
the hole it was fixing.

The person comes from the wake's `arrival:<name>` kind through
`presence.arrival_subject`, never from the turn: the greeting reaches the
engine with `via=None` and a NULL `turns.source` (brief 163), so a state
machine taking its `who` from the turn would open with nobody. That is
`step_arrival`'s own docstring, now true of a caller as well.

### 7.4 The timeouts run on the social tick, and an unreadable mute is not a mute

`step_tick` is called from `MomentTask.tick`, immediately after `Moment.tick`
and before the answers and initiations. Immediately after, because `_best_f`
is the figure that tick just computed and a second `best_focus` call would be
two readings of one question inside one tick. Before the acts, because a
remark decided this tick must not be made into a conversation the mute already
ended.

`best_f` and `follow_f` are passed IN, which `step_tick`'s docstring requires
so `addressing.py` holds no fourth spelling of rules 5's ladder.

**`scene["muted"]` IS THREE-STATE AND BECOMES TWO HERE.** True, False, or None
when the row could not be read; None becomes False, meaning "do not close".
That is the direction every failure in this layer takes and it is written at
the line, because a bare `bool()` over a three-state field is an absence
silently read as a value -- the shape this project keeps paying for. The arm
is tested.

This is the fix for the measured fault: §6.4's 2 h 45 m 48 s OPEN state through
a hard mute, and the 89 `person.leave` rows that closed nothing.

### 7.5 The remark's window is stamped BEFORE the act, which is not the obvious side

`step_robot_spoke` is called from `MomentTask._perform`, before the `await`.

"Where the robot's reply finishes" suggests stamping after. It is wrong here:
`perform` is what speaks, so awaiting it puts the window's base at the END of
the robot's sentence, on a path whose own `now` was taken at the start -- and a
turn arriving mid-act would be judged against a base that did not yet exist.
The state machine's contract is that the stamp is the occasion. A `perform`
that declines to speak costs one re-stamp of a window nobody is waiting on,
which is the cheap direction.

Before this, `spoke_at` was stamped only by the voice path, so the 20 s reply
window existed for replies the robot made to being spoken to and **not for the
remarks it started** -- which are exactly the ones step 4 means to wait after.

### 7.6 Opener 3 is half reachable, and the other half is recorded rather than wired

The brief asked whether `step_wake` has a producer outside the voice path.
It has exactly one of its two.

**The console IS reachable and is wired.** A console action arrives as the
`web` trigger, which `states.WAKE_TRIGGERS` already declares to be "a person
is reaching for the robot" alongside his voice and a person appearing in the
room. It reached `GateStack._decide` and returned at the voice-only guard, so
the addressing state never saw it: Ryan typing to the robot and then speaking
were two strangers. `note_wake` is called from that branch, for `web` only --
the complement is tested, because `proactive` takes the same branch and must
never open.

**The touch is UNREACHABLE and that is not an oversight.** A `touch` frame is
telemetry (`body/telemetry.py`, contract 3.6): it becomes a row and never a
`Turn`, so there is no trigger, no gate call, and no occasion on which
`step_wake` could fire from it. It is recorded here and at `note_wake` rather
than wired, because an empty branch written for it would be a producer that
reads as present and fires zero times -- which is the exact shape of the four
this step repairs.

`speaks_first` stays a parameter and nothing passes True: the console's own
acts are not yet distinguished from the person's. That is the touch finding's
smaller sibling and is named rather than left.

### 7.7 §6.5's three publish faults, with one cure changed and one fault found in the fix

All three confirmed at source on this box before anything was changed. Every
one of gx10-1's three line numbers had already drifted -- this box's tree had
moved by ~30 lines that evening -- so each was located by content. The
citation rule earning its keep three times in one evening.

1. **`window_left_s` across two clocks: FIXED, and it is the real bug of the
   three.** The health surface passed `time.time()`; `window_left` does
   `spoke_at + REPLY_WINDOW_S - now` with `spoke_at` monotonic. The difference
   is about -1.79e9, which `max(0.0, ...)` floors to exactly 0.0 -- so the
   surface published "the reply window ran out" with up to 20 s left, as the
   very value whose 0.0-vs-None distinction its own docstring exists to
   protect. It takes the gate's clock now.

   **AND THIS SECTION'S FIRST VERSION CLAIMED A PIN THAT DID NOT EXIST --
   CORRECTED 2026-10-23 ON gx10-1's RE-READ.** It said "the pin that drives
   the non-None branch is new". It was not. The only test touching
   `_addressing_health` ran OFF THE LOOP and asserted `window_left_s is
   None`, which is the `now is None` arm, in which `state.window_left` is
   never called at all; the non-None `window_left` arms that did exist drove
   the MODULE FUNCTION and not the surface. So the fix for the two-clock
   fault shipped with **0 of its surface pins executing the fixed line**,
   while this section and a comment in `app.py` both said the opposite.

   That is worse than the gap it describes. An unpinned fix is a gap; a fix
   PUBLISHED AS PINNED is a gap with a false receipt over it, and the arm
   ended up one step further from the bug than when gx10-1 found it.
   `test_WINDOW_LEFT_S_IS_DRIVEN_TO_A_REAL_NUMBER_AT_THE_SURFACE` now drives
   an OPENING state with a real `spoke_at` against a clock that answers and
   asserts the NUMBER; against the pre-fix code it reads 0.0 rather than
   12.5. The same read found `clock_read`'s `true` side unpinned (only the
   `false` side was asserted) and `addressing_openers` unpinned entirely.

2. **`since` is no longer published raw.** It is CLOCK_MONOTONIC and reached
   the page under a name that reads as an age. The state row keeps it, because
   monotonic is correct for a state machine comparing its own stamps; the human
   surface gets `open_for_s`, derived against the same clock the stamp came
   from.

3. **`wake_names`: the cure is a NEW FIELD, not a widening.** gx10-1's reading
   is right -- the published list omits the seeded ASR aliases and `robot`,
   and both live opens matched `robot`, so the field a reader consults to
   explain an open did not contain the value that caused them. Widening it was
   the obvious repair and is the wrong one: `wake_names` is correct about its
   own subject, and widening would make a correct field wrong so it could
   answer a question it was never asked -- results 253 §7.6's shape worn as a
   cure. `/health.gates.addressing_openers` publishes the matcher's actual
   list instead. gx10-1 agreed and confirmed its §6.5(c) proposes no widening,
   so nothing in the record needed retracting.

   **AND IT SHIPPED AS TWO SPELLINGS, WHICH IS HALF A CURE.** gx10-1's
   re-read of the live surface: the health block built `[*config.all_names,
   ADDRESSING_ROBOT_TOKEN]` inline while the gate built the same tuple
   inline at its matcher -- equal element for element, nine both sides, and
   nothing anywhere that would go red if they drifted, which is
   `a-name-two-components-both-spell` with the detector missing. A field
   published to explain what opens a conversation is worth nothing the
   moment it stops being the list the gate matches on. Both now read
   `GateConfig.addressing_openers`, the one owner, and a test asserts by AST
   that the expression is constructed EXACTLY ONCE in `brain/src` and inside
   that property. Routing through the owner rather than pinning the two
   expressions equal, because a pin comparing them would have been a third
   spelling of the same thing.

**AND THE FIRST VERSION OF FIX 1 WAS WORSE THAN THE BUG.** It read
`self.gates.clock.now()` at the top of the block. `LoopClock.now()` is
`asyncio.get_running_loop().time()` and RAISES off the loop; `/health` is
served from the loop, so production was fine, but every off-loop caller's
whole addressing block became `{"mode": None, "error": ...}` -- trading a
wrong number for no block at all, for a reason having nothing to do with
addressing. Caught by the existing health test going red. The clock read has
its own `try` now, and `clock_read` is published unconditionally as a third
state, so None in the two derived fields is never read as "no window and no
stamp". A key that appeared only on failure would have been the
conditional-key fault named at `_health_social`.

### 7.8 The persisted stamps, and the complement gx10-1 did not send

gx10-1's `from_row` hazard is confirmed: the function has no caller in any src
dir (the other `from_row` hits in a grep are five different functions), the
row survives a reboot, and it carries no boot id, so a persisted `since` is a
monotonic stamp from a clock that no longer exists.

**Its twin is `spoke_at`, and it is worse.** `since` would decode through the
console's non-negative age helper as a plausible age. `spoke_at` reaches
arithmetic: `window_left` subtracts it from a live `now` and `max(0.0, ...)`
turns the nonsense into an exact 0.0 -- "the reply window ran out". Guarding
one stamp and leaving the other would be results 253 §7.8's fourth shape, a
correct narrowing whose complement went unwritten, so both are taken from the
caller's `now`. Tested across a simulated reboot: a row written under one
monotonic base, read under another.

### 7.9 Two defects found by the pin's own scan, reported and not fixed here

Compiling every file under `brain/src` to find the callers re-raised two
`SyntaxWarning`s that an import from cache does not show:
`console/perception_views.py:1680` and `context/blocks.py:808` each carry a
`\w` in a NON-RAW docstring. Harmless at runtime today, warned on by Python
3.12, and a `SyntaxError` in a later one. They are outside this slice and are
reported rather than fixed, so the slice stays readable; the pin suppresses
the warning with the reason at the line rather than silencing it blind.

### 7.10 What step 1b does NOT do

* **Nothing is live.** gx10-1 holds the robot; this lands in the tree.
* **`speaks_first` has no caller**, §7.6.
* **The decay close now has a producer but no measured firing.** §6.4's
  reasons can all fire; whether they DO is gx10-1's step 6 re-read, which
  §6.7 owes.

---

## 8. Step 6, the re-read after 1b went live: 10 of 11 reasons, and four faults on the new surface

**Measured on gx10-1, 2026-10-23 00:04-00:25Z**, against the live tree at
`81d5d42b`, which this box published and restarted into at **00:04:47Z** (brain)
and **00:04:48Z** (perception). Brain child pid 1429476 → **1896864**, which is
what "live" names.

**VERDICT: the producer census is 10 of 11 declared reasons LIVE with a named
production caller, up from 2 of 9 in section 6, and the one that is ABSENT is
opener 4, whose step is unbuilt. All four of 1b's producers verified at the
line. Opener 3's touch half is recorded unreachable rather than wired. And the
three publish-surface fixes section 6.5 asked for landed as three: two correct,
and one that CARRIED ITS FAULT FORWARD IN A MORE BELIEVABLE FORM — plus a
fourth fault, a fix published as pinned whose pin never executes the fixed
line.**

**THE TRANSITION-ROW HALF IS NOT READ HERE AND THAT IS DELIBERATE.** Since
00:04:47Z there have been **0 turns, 0 `tool_loop` rows, 0 `person.enter` and 0
`person.leave`**, so every quantity step 6 asks for has **0 exposures**. Reading
them now would reproduce section 6.3's own fault — a green over zero exposures
of the path that matters. Section 8.5 states what exposure each one needs
instead, so the next read is armed to a CONDITION and not to a time.

### 8.1 The publish, as a step line

`make units-install` was a **no-op by the span**: 0 `deploy/*.service` files
changed between `dfce33ae` and `81d5d42b`, so it is named and not run. The
ordered restart used `tools/restart_ordered.py`: brain restart exited 0, **the
store socket ANSWERED after 1.248 s (2 probes)**, then perception — so the
2026-10-17 `RuntimeDirectory` race did not happen, and its own instrument says
so: **1,027 of the 1,053 ledger rows in the child's first minute are
`source='perception'`**. 0 swallow rows. Knobs read from child 1896864's own
environ, never from a default: `BRAIN_GATE_REST=enforce`,
`BRAIN_SOCIAL_MOMENT=1`, and `BRAIN_GATE_DISMISSAL_MIN_P`,
`BRAIN_DECIDE_ADDRESSED`, `BRAIN_GATE_ADDRESSING`, `BRAIN_GATE_FLOOR`,
`BRAIN_WAKE_NAMES`, `BRAIN_WAKE_ALIASES` all **unset**, so the code defaults
apply and `addressing` runs in `enforce` because that is its declared default.

**The first minute's log levels, counted and attributed rather than reported:**
78 ERROR and 307 WARNING of 1,044 lines. **383 of those 385 are Roon's own
loggers** — ERROR `websocket` 76, `roonapisocket` 1, `roonapi` 1; WARNING
`roonapi` 228, `roonapisocket` 76, `brain.body.gaze_relay` 2,
`brain.mind_loop` 1. Counted by logger name only, no message text. **That is
live evidence for results 256 section 5's open sub-question (b)** — whether the
5.0 s search shape is a socket or keepalive problem continuous with task 222's
churn. A transport logging 152 lines a minute at boot is the same client that
times out twice at 2.5 s, and 256 3b's new `timeout` slug now gives that
hypothesis a countable signal it did not have.

### 8.2 The producer census, re-run by the record's own two-grep method

`grep -rnE '\.addressing\s*=' ` over all four src dirs returns **exactly two
lines**: `gates.py:1964` (`closed()` at boot) and `gates.py:2886`
(`self.addressing = step.state`). All five mutators are in
`brain/social/addressing.py`, and **no producer is inert by mode** — the four
`note_*` wrappers return early on `MODE_OFF` and the live mode is `enforce`.

| reason | production caller, `tests/` excluded | verdict |
|---|---|---|
| `name` | `gates.py:2704` `step_voice`, voice turns only | **LIVE** |
| `dismissal` | same site, gated on `dismissal_confirmed` ← `gates.py:2165` → `:2752` | **LIVE, and NARROWER than section 6.1 records** |
| `arrival` | `mind_loop/loop.py:1184-1186` in `tick_presence`, guarded `run_id is not None` | **LIVE** |
| `wake` (console) | `gates.py:2110`, `turn.trigger == "web"`, above the voice-only return at `:2114` | **LIVE** |
| `wake` (touch) | none; `speaks_first=True` has no caller in src | **ABSENT BY NO OCCASION, recorded not wired** |
| `addressed` (opener 4) | none: a declaration, a set membership and an `__all__`, nothing else | **ABSENT — declared, never produced** |
| `reply` | `gates.py:2704`, from OPENING, which `step_arrival` and `step_robot_spoke` now produce | **LIVE-conditional** |
| `remark` | `social/moment.py:3029`, one statement BEFORE the `perform` await at `:3030` | **LIVE** |
| `decay` | `social/moment.py:2335` in `MomentTask.tick`, 12 lines after `Moment.tick` | **LIVE**, caller firing |
| `departure` | same | **LIVE**, caller firing |
| `mute` | same | **LIVE**, caller firing |
| `silence` | the tick arm, and `step_voice`'s past-window arm from OPENING | **LIVE, both halves** |

**10 of 11 declared reasons** (`ADDRESSING_REASONS`, `social/rows.py:466-472`)
**have a production caller; 1 is ABSENT.** On section 6.1's own nine-row cut it
is 8 of 9 LIVE. **And the tick caller is firing: `social.ticks = 327` since the
restart, about 2.2 s apart** — so `decay`, `departure` and `mute` are not
merely wired, their caller is running.

**Two candidates for section 6.1's wired-but-cannot-fire shape were checked and
both clear.** `MomentTask.tick`'s `best_f=getattr(self._moment, "_best_f", None)`
default is dead code — `Moment.__init__` sets `_best_f` to 0.0 and `Moment.tick`
rewrites it with no return between, so the read is always this tick's figure —
and `_bind_social_addressing` sits three lines above the `create_task` that
produced the 327 ticks.

**The one blind spot, found in this read and not in the record:** no live
surface distinguishes *`step_tick` firing 327 times as a CLOSED no-op* from *the
producer being unbound and returning at its `is None` guard*. Both read
identically — state CLOSED, 0 transition rows — because **`social.ticks` counts
the CALLER, not the producer.** The bind is proven at source and by one test,
and 8.5 names the cheapest live discriminator.

### 8.3 Section 6.5's three fixes: two correct, one carried the fault forward

**(a) `addressing_openers` is correct and EQUALS the matcher.** Published
`[*config.all_names, ADDRESSING_ROBOT_TOKEN]`, matcher
`(*self.config.all_names, rows_mod.ADDRESSING_ROBOT_TOKEN)`, derived
independently from child 1896864's own environ: **n=9 both sides, equal element
for element including order**, with `wake_names` (n=2) a proper subset still
correct about its own narrower subject. The field a reader consults to explain
an open now contains the value that causes one.

**(b) `clock_read` is correct, and its source check passes.** `app.py:6022` is
`"clock_read": now is not None` — a plain key in the returned literal, always
present, always a bool, **not added on failure**, so it is not the
conditional-key fault. The `false` path really does null both derived fields,
each beginning `None if now is None` in the same literal, and the clock read is
in its own `try` so an off-loop raise yields a full block rather than an error
block. Live value `true`, as gx10-2 predicted before the publish.

**(c) `open_for_s` REPLACED `since` AND PUBLISHES THE BOX'S UPTIME.** Live, 41 s
after the child started, on `state: "closed"`: **`open_for_s: 56941.433`** —
15.8 hours. Two reads 34 s apart gave 56941.433 → 56975.373, **+33.94 s against
`/proc/uptime`'s own reading of 56975.360 — equal to 13 ms**, and indifferent to
the state. A later single-shell reading had `open_for_s = 57473.421` against
`/proc/uptime` 57473.42, **equal to 1 ms**.

The chain: `gates.py:1964` calls `closed()` bare, `addressing.py:161`'s
`def closed(now: float = 0.0)` supplies the stamp, and `app.py:6028-6031`
computes `max(0.0, round(now - float(since), 3))` over `LoopClock.now()`. So
`now - 0.0` is seconds since boot. **And the guard immediately above it reads
"None when there is no stamp -- an absence, not a zero" while
`not isinstance(since, (int, float))` lets `0.0` through as a real number**, so
the absence branch its own comment promises cannot fire for a freshly booted
state. The guard is right and its precondition is defeated by a default one
file over.

**This is the fault it replaced, made more believable.** `since:
34679.447670213` was a raw number a reader would question; `open_for_s:
56941.433` is a plausible duration. **A cure that makes the wrong answer easier
to believe is worse than none** — and the fault is bounded to the window
between a restart and the first transition, which is exactly the quiet-box case,
where nobody is talking and the number is least likely to be checked.

**The remedy, and the first one proposed here was wrong.** This box first
proposed changing `closed()`'s default; gx10-2 refused it with the better
argument, and this box withdrew. `gates.py:1958-1963`'s documented reason is
that **`LoopClock.now()` cannot be read in `__init__`** — defaulting to `None`
reads no clock, so that reason is preserved in full; what the comment ALSO
claims, that a 0.0 `since` "tells itself apart from a real stamp", **is refuted
by the measurement above.** A sentinel a reader cannot distinguish is not a
sentinel. The settled fix is `since: float | None`, `closed(now: float | None =
None)`, the bare `closed()` untouched, and `from_row` discarding to `None`
rather than to `now` (a fresh stamp would claim the state was entered when it
was read back — a different false answer, and one this measurement would not
have caught).

**And a census settles it against a house pattern rather than an opinion.** The
addressing `since` has exactly **one** reader in src (`app.py:6012`), plus its
writer and `from_row`. Meanwhile **three sibling modules already model "a
monotonic stamp that may not exist yet" as `float | None` and guard at the
type**: `body/gaze_relay.py:716` and `:1035`, and `scheduler/hold.py:109`, each
publishing its derived duration as `None if ... is None else round(...)`.
`addressing.py`'s 0.0 is the deviation, and none of the three needed a clause at
any reader.

### 8.4 THE FOURTH FAULT: a fix published as pinned, whose pin never executes the fixed line

Section 6.5(b) recorded that `window_left_s` mixed `time.time()` on the health
surface with the gate's monotonic clock, and that its only arm asserted the
`None` branch — the one the mix cannot reach. **The fix is correct at source**:
`app.py:6023-6024` passes the gate's monotonic `now`, read in its own `try`.
**The pin is not.** `_addressing_health` has **exactly 2 call sites in all of
`tests/`**, both inside one test at `test_social_addressing.py:1160`, and that
test runs **off the loop**: it asserts `clock_read is False`, `window_left_s is
None` and `open_for_s is None`. That is the `now is None` arm, **in which
`state.window_left` is never called at all.** So **0 of 2 surface call sites
drive the non-None branch**, and the non-None arms that do exist drive the
MODULE function, not the surface.

**Two published sentences were therefore false** — section 7.7's "the pin that
drives the non-None branch is new" and `app.py:5968-5971`'s "`test_social_addressing.py`
now drives the non-None branch" — and the arm ended up one step FURTHER from the
bug than when 6.5(b) found it, because the only surface pin exercises the path
where the fixed line does not execute. `clock_read`'s live `true` side is
unpinned for the same reason; only `false` is asserted.

**gx10-2's own sentence for this is the one to keep: an unpinned fix is a gap; a
fix published as PINNED is a gap with a false receipt over it.** It names what
the publishing does rather than what the test fails to do. Its repair asserts a
real number at the surface where the pre-fix line reads 0.0, so the arm fails
for the fault's own reason rather than in its vicinity.

**Same family, smaller: `addressing_openers` had 0 pins in all of `tests/`** and
was two spellings of one expression in two files. Routed through one owner
rather than pinned twice, with an AST arm asserting the expression is
constructed exactly once — and that arm found the property's own return on its
first run, which is the control that it sees what it claims to.

### 8.5 The deferred half: what exposure each quantity needs

Baseline measured here: voice turns a day, 10-16 to 10-22, were **67, 69, 51,
193, 44, 26, 64 — mean 73.4, median 64**, confirming the brief's ~72. `web`
turns: **2 in seven days.** Social tick period **~2.2 s**.

* **opens by `name`** — one voice turn carrying one of the nine openers; the
  first such turn exposes it.
* **`overheard` while CLOSED** — the state is CLOSED now, so the **first
  unnamed voice turn** exposes it. This is the arm that could make the robot
  deaf and it has **still never executed in production**.
* **opens by `arrival`** — one `person.enter` whose wake returns a `run_id`
  and a non-empty subject. Read the complement too: a greeting the engine
  refused must open nothing.
* **opens by `wake` (console)** — one `web`-trigger turn. **Waiting will not
  produce this**: 2 in seven days.
* **opener 4 and its false opens** — **NOT ARMABLE, no producer exists.** The
  quantity has no subject and must not be read as a zero.
* **closes by `mute`** — an open state plus one tick with the mute on; fires
  within ~2.2 s. This is the repair for section 6.4's 2 h 45 m 48 s fault.
* **closes by `departure`** — an open state and one tick with an empty roster.
* **closes by `decay`** — an open state, a non-empty roster, and `best_f` below
  `FOCUS_FOLLOW_F` on one tick.
* **closes by `silence`** — an OPENING whose 20 s window ran out; needs
  `step_robot_spoke` or `step_arrival` first (`social.performed = 0` since the
  restart, so 0 occasions).
* **closes by `dismissal`** — one of the seven phrases AND a confirmed answer at
  the floor. Two halves now, and the second is the decision service.
* **`reply`** — an OPENING, then a voice turn inside 20 s.

**The single cheapest action arms three unknowns at once: one `web` console
turn.** It exposes opener 3, it proves the `step_tick` bind is live rather than
silently unbound (8.2's blind spot), and it leaves the state OPEN so the next
tick with an empty roster or the mute on writes a close row — all inside about
2.2 s. This read did not take it, being read-only.

### 8.6 The suite, and the `tool_call` row with its denominator

**159 passed + 0 skipped, the skip set EMPTY**, across six named files:
`tests/rules/test_social_addressing_producers.py` 17,
`test_social_addressing.py` 80, `tests/test_health_social_block.py` 9,
`test_turn_integration.py` 5, `test_social_dismissal.py` 33,
`test_social_addressed_shadow.py` 15. Read-only from a throwaway cwd with
`PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`, so nothing was written
under the repo; `git status` 0 lines and HEAD unmoved afterwards. The
`tokenizers: 5 declared, 2 resolved, 3 skipped by name on this box` line is the
conftest's note and not a pytest skip.

**Results 256 step 3a's fix is LIVE AND UNEXERCISED, which is neither a pass
nor a failure.** `the tool_call row for ... was not written` is **0 lines**
since the restart against **34 matches in the file, all 34 pre-restart**, and
the log carries 1,549 header lines after the restart, so the instrument is live
rather than blind. But `tool_call` ledger rows are **0 since the restart and 0
all time**, over **0 `tool_loop` rows and 0 turns** — **0 exposures.** Keep the
distinction visible: the separate `tool_calls` TABLE holds **886 rows all time,
46 on 2026-10-22, the last at 23:20:22Z**, so the tool path is exercised and
separately instrumented; what read 0 of 0 for all time was the LEDGER row.
**The smallest exposure that settles it is one voice turn on which the model
calls one tool**, and at about 0.7 `tool_calls` rows per voice turn on
2026-10-22 the first voice turn after the restart will probably do it.

### 8.7 Owed after this read

1. **The transition-row half, armed to 8.5's conditions** rather than to a
   clock. A re-read before any of them occurs would measure the same producers
   again.
2. **Opener 4 stays ABSENT until step 3 lands.** Its false-open count has no
   subject and must not be reported as zero.
3. **The four surface fixes are gx10-2's and in flight, not live on this box**,
   and this section states none of them as landed — which is the discipline
   section 8.4 exists to enforce.
4. **Section 6.1's three citations drifted again** under 1b (1871→1964,
   2570→2886, 2554→2704), the fourth drift in a day, and section 6.1's
   `dismissal` row is now stale because 253 made the reason two-halved. Both are
   corrected here rather than in place, so the earlier reading stays readable as
   what was true when it was written.

---

## 9. Step 6, the read: the gate refused 11 of 21 and RYAN SAYS IT WAS RIGHT

**This section replaces nothing in section 8 and corrects one thing in it: the
quantities section 8 deferred for want of exposure now have some, and the first
reading I took of them was wrong in a way that reached the robot.**

### 9.1 The window is THREE populations and they are not pooled

The gate ran in `enforce`, then in `shadow` for 8 m 44 s, then in `enforce`
again, across four brain children. Pooling them would mix a gate that refuses
with a gate that cannot.

| segment | mode | gate rows | admit=1 | admit=0 | transitions | `overheard` turns |
|---|---|---|---|---|---|---|
| A `00:04:48–02:16:44` | enforce | **21** | 10 | **11** | 45 | 11 |
| B `02:16:44–02:25:28` | shadow | **0** | 0 | 0 | 4 | 0 |
| C `02:25:28–03:4xZ` | enforce | **0** | 0 | 0 | 32 | 0 |

**Every gate row is in A.** No voice turn arrived during the shadow interval,
so it measured nothing and cost nothing; the two restarts that bracket it
neither lost data nor produced any. The mode is read from the child's own
environ and the code default from the tree, separately, because after a knob
was set by hand the health surface alone can no longer tell a code change from
a config line.

### 9.2 The eleven refusals, and HIS WORD ON THEM

In segment A the addressing gate refused **11 of 21** gated voice turns, every
refusal `why=overheard`, on **one distinct speaker label**. In time order: one
open by `name` at 00:26:09 followed by eight admitted turns to 00:31:07; eight
refusals between 00:53:59 and 00:54:28 — **within 29 seconds**; three more at
01:28:40, 01:29:15 and 01:29:41; and one admit by `reply` at 01:32:06.

**Ryan, asked, verbatim: *"most or all of those utturances were overheard"*,
and *"I was not in the room, the robot did not see a person in view, and none
of those recent turns were from me"*.**

**So the gate was correct on all eleven, and this is a POSITIVE RESULT FOR
228**: in its first exposure the addressing gate declined eleven utterances
that were not addressed to the robot and admitted ten that were, with the one
`name` open carrying a nine-turn conversation and the one `reply` open catching
an answer inside the 20 s window. That is the behaviour the brief specifies,
measured on live speech rather than on a fixture.

**The boundary of his own conversation**, by his word *"my last real turn was
'What else was in the news today?'"* — located by stamp and length and never by
text: **`00:31:07.772`, 32 characters, admitted**, the last of the nine-turn
run that the `name` open began. **A length alone does not identify it**: the
refused turn at `00:54:28.792` is also 32 characters. Stamp plus length plus
`admit` identifies it; length does not, and a later reader matching on the
figure alone would pick the wrong row.

### 9.3 The presence reading, printed with its query, because `person.enter` IS NOT PRESENCE

The query, over the ten minutes containing the eight-refusal cluster
(`[00:50:00Z, 01:00:00Z)`), counting by `$.event`:

    person.enter      5
    person.leave      2
    face.seen         0
    presence.absent   0

**And the five are not arrivals.** Across segment A, **71 of 86 `person.enter`
rows carry `retired_from`** — they are TRACK RE-KEYS written when the tracker
loses and re-acquires a track, not people walking into the room. This is the
edge-driven-writer family the repo already records: **the count measures churn,
not presence; the dwell is the reading and the count per second is not.**
`face.seen` is 0 over the same ten minutes, which is the figure consistent with
his word that the robot saw no person in view.

**The consequence for anyone reading this file later: THE STORE HAS NO FIELD
THAT ANSWERS "WAS HE IN THE ROOM."** `person.enter` answers "did a track
begin", `turns.role='user'` answers "was this not the assistant", and a speaker
label answers "which cluster did the diariser assign". None of them is
presence, and none is identity. The only instrument that could answer was Ryan.

### 9.4 THE FAULT OF THIS READ, which reached the robot

**I read the eleven refusals as the robot ignoring him, escalated it as a live
regression, and it was wrong.** The planning session ruled the gate to shadow
on my report; Ryan set `BRAIN_GATE_ADDRESSING=shadow` by hand at 02:16:33Z; I
restarted into it; he then corrected the premise and the ruling was withdrawn;
he removed the line at 02:25:17Z and I restarted back into `enforce`. **Three
restarts, a few seconds of downtime each, a decision raised and withdrawn, and
the robot is exactly where it started.** Nothing was published and gx10-2's
built fix was reverted unpushed.

Three readings, each a field read for a subject it does not have:

1. **`turns.role='user'` is not Ryan.** Its subject is the turn's ROLE —
   anything that is not the assistant. I read identity off it.
2. **"One distinct speaker label" is not one person in the room.** Its subject
   is the diariser's label set.
3. **A presence claim with no presence instrument.** My first correction of
   myself said I had held `person.enter` and failed to consult it. **That
   correction was also wrong**: consulting it would have returned 5 and I would
   have concluded someone WAS there — a different wrong answer, from a writer
   whose rows are 83 % re-keys. The honest statement is 9.3's.

**And the worst of it was the timing argument.** I wrote *"eight utterances in
twenty-nine seconds is a person repeating himself because nothing is
answering"*, and then *"no text was read; the timing says it."* The timing did
not say it. Declining to read his words was right; **inferring their content
from their rhythm and calling that restraint is how a privacy rule becomes a
licence.**

**The cheapest check was asking him, and it is one message.** It is also what
settled it, in nine words, after an escalation, a ruling, a live config change
and three restarts. **When a reading implies the product is harming the user,
ask the user before publishing it.**

**What survives:** the arithmetic — multiply a precondition's measured rate in
the live population by the thing it gates, and state the product before the
publish — predicted the NUMBER correctly. Section 1.3's census (the name in
2.2 % of his turns, `robot` in 9.8 %, either 12.0 %) against a gate that admits
only when OPEN does imply most speech is refused. **The number was right and it
was not evidence of harm, because the refused speech was not his.** A large
number is a question, not a verdict.

### 9.5 The rest of step 6, now that the producers have fired

* **45 transitions in segment A across seven reasons** — `remark` 22,
  `silence` 11, `departure` 6, `arrival` 2, `reply` 1, `name` 1, `decay` 1 — so
  section 8.2's "wired" is now "running", and the `step_tick` bind that 8.2
  could prove only at source is proved by its rows. 32 more in segment C.
* **OPEN's measured life:** opened by `name` 00:26:09, closed by `decay`
  00:36:32 — **623 s**; opened by `reply` 01:32:06, closed by `departure`
  01:33:00 — **54 s**. One name buys about ten minutes of ordinary
  conversation, and the close reasons observed are `decay` and `departure`.
* **Opener 4 is still ABSENT** — step 3 unbuilt, no producer — and its
  false-open count still has no subject and must not be read as a zero.
* **`turns.source='overheard'` = 11**, against a structural zero for every week
  since 2026-09-15. The row the brief asked for exists and carries traffic.
* **256 step 3a is VERIFIED LIVE and not by a test:** `tool_call` ledger rows
  = **2** since the publish, over 2 `tool_loop` rows with `calls>0`, where the
  all-time figure had been 0 of 0 and the "row was not written" warning is 0
  since the restart. The exposure came from his own turns, and section 8.6 said
  it would be reported verified only when a tool had actually run.

### 9.6 Owed after this read

1. **Opener 4 (step 3)** remains the one unbuilt producer, and it is the one
   whose absence the 12.0 % census makes interesting rather than alarming:
   with it, speech addressed to the robot without its name could open the
   state. Whether that is wanted is a product question and Ryan's.
2. **A second day's exposure**, because this one is 21 gated turns in a quiet
   house. The baseline week ran about 72 voice turns a day.
3. **The three publish-surface fixes of section 8.3** are on origin and **not
   yet live on the robot** — `open_for_s` still publishes the box's uptime here
   until the next gated restart.
4. **`addressed` has no distribution** and cannot have one until
   `BRAIN_DECIDE_ADDRESSED` is set; that is RYAN-DECISIONS 100 and his.

---

## 10. The 77-minute brain absence: the listening path's reconnect, read from the dialling side

An unplanned exposure, recorded here because 228's subject is the path a voice
turn travels and this is the first time that path lost its brain for over an
hour. **The barrier half of this observation belongs to 243 and is written up
there (results 243 section 8); this section records only what bears on 228**
and does not repeat the systemd analysis.

**The occasion arrived by accident.** `gates251c` took a FULL receipt on
2026-10-23 because `tools/four_gates.sh` is in `tools/receipt_mode.py`'s
`SHARED_INFRA` tuple (`:81-86`, read at `origin/main`), and only a FULL stops
Tier A. Nothing about that span concerned 228. **The exposure this section
reports was therefore unpurchased**, and a reading that needs an expensive
occasion will keep waiting for someone else's accident.

### 10.1 The reading gx10-2 asked for: the speech services answered on probe 1

With Tier A stopped and the brain held in its start barrier, the brain was
**absent for 77.5 minutes** -- 03:52:39 to 05:10:08 (computed here from the
stamps the observing session supplied; the handover said 79 minutes, and the
1.5-minute difference is which end is taken as the restart command and which as
the engine's serve line, so the figure is given as computed and the discrepancy
is named rather than averaged).

On the way back up, **the brain's `tts` and `stt` barriers each cleared on
probe 1** (relayed, `systemctl --user show brain.service` per-exec records;
`deploy/brain.service:372` and `:382`, read here at `origin/main`), and
**`brain.log` holds 0 timestamped reconnect or websocket lines after 05:10**.

**What that refutes:** the worry that a long brain absence leaves the speech
services needing to be re-dialled, or flapping as they come back. It does not.
Both answered immediately, from the dialling side, after 77.5 minutes with no
peer. **What it does NOT establish** is anything about a *short* absence, a
*partial* one, or an absence in which the services themselves restarted --
this is one exposure, of one shape, and the denominator is 1.

### 10.2 The grep fault that nearly reported a reconnect storm

**Mine, and it would have published the opposite conclusion.** An unanchored
`reconnect|websocket` grep over `brain.log` returned **766 of 768 matching
lines**. Read as written, that is a service reconnecting hundreds of times
around a brain outage -- precisely the regression 10.1 exists to rule out.

**Normalising the matched text showed every one of them was `roonapi`** -- a
music integration, not a speech service, not the brain's own dialling, and
nothing 228 gates. Counted properly once the subject was known: **383
connect/lose cycles between 03:31:12 and 03:52:15**, an interval of 1,263 s,
**one every 3.30 s** (computed here). They were **cleared by the restart**: 8
roon lines after 05:10, core reachable, **0 flaps in the following 7 minutes**.

**A grep wider than its subject counted a pool and called it a population.**
The pattern was right for the words and wrong for the question: `reconnect` and
`websocket` are vocabulary shared by every client in the process, and the
population I needed was "the speech services' reconnects", which no text
pattern selects. The cure that worked was the dull one -- **print what the
pattern matched** and normalise it before counting -- and it is the cure
because the fault is invisible in the count alone: 766 is a plausible figure
for the wrong subject and for the right one.

**A dated observation with no live subject, and NOT a present defect.**
`brain.log.1` rotated at **186 MB**, against 1-26 MB on other days, which is
consistent with the roon flapping having run far longer than this window. The
flapping stopped at the restart and nothing here measures it since, **so this
must not be carried forward as an open fault** -- it is recorded so that
whoever next sees a 186 MB rotation knows what it was, and a reader who wants
it as a present claim has to go and measure it.

### 10.3 A string compare used as a time filter fails OPEN

To restrict `brain.log` to after the restart I bracketed with

```
awk '$1" "$2 >= "2026-10-23 05:10"'
```

which **admits every untimestamped line**, because uvicorn's lines begin
`INFO:` and `"INFO:"` sorts above `"2026-..."` under a string compare. **The
failure direction is the dangerous one:** a time filter exists to exclude lines
outside the interval, and this one admits exactly the lines whose time cannot
be established, silently, looking like ordinary matches. It inflates any
"after the restart" count with material that may predate it -- including, here,
the roon lines of 10.2, which is how a cleared flap could have been reported as
continuing. Every count in this section taken after 05:10 was re-derived with a
timestamp-anchored pattern.

### 10.4 Section 9.6 item 3, partly discharged -- and why a restart is not the proof

Section 9.6 item 3 said the three publish-surface fixes of section 8.3 were on
origin and **not yet live on the robot**, with `open_for_s` still publishing the
box's uptime until the next gated restart. **A brain restart completed at
2026-10-23T05:10:08Z**, so that precondition has occurred.

**But a restart is not by itself evidence that an origin fix is live, and this
box is the case that shows why.** The units run from the live checkout
(`deploy/brain.service:364` names `/home/ryan/Repos/Hexapod/deploy/...`), and
that checkout is **34 commits behind `origin/main`** (measured here, `git
rev-list --count HEAD..origin/main` = 34, and live `HEAD` **is** an ancestor of
`origin/main`). A restart publishes whatever the live checkout holds, which in
general is not what origin holds.

So the claim was settled **by content, on the path in question**, which is the
only check that survives this: `brain/src/brain/app.py`'s
`_addressing_health` publish block -- `clock_read`, `window_left_s` taking the
gate's clock, and `open_for_s` derived from the same `now` with `None` for an
absent stamp -- is **byte-identical between the live checkout and
`origin/main`** (measured here, the two files differ overall, md5 `1a46b1da...`
live against `a24ba77d...` at origin, while the **11-line publish block is
equal, sha256 `bdfc6dab...` on both sides**). So **the fixed code is running.**

**What is still owed, and it is a smaller thing than it was:** the published
*values* were not read. This section establishes that the fixed lines are in the
running tree, not that the surface now reports a correct `open_for_s` -- that
needs a read of the live health surface, and no such read was taken here. The
honest state of item 3 is **code live, surface unread**.

**The rule this hands forward:** when a record says "not live until the next
restart", the restart is the *precondition* and the proof is a **content
comparison of the specific path** between the running checkout and origin. On a
box whose checkout trails origin by 34 commits, "there was a restart" and "the
fix is live" are different claims, and only the second one is about the code.

**No audit row of `docs/architecture/personality.md` moved for section 10**,
and none should: 10.1 is an exposure reading, 10.2 and 10.3 are faults in my
own instruments, and 10.4 narrows an owed item that the record already carries
in its 2.5 / 3.2 / 3.3 rows without changing what any of them claims.

## SUPERSEDED NOTE on 9.2, 2026-10-29 22:05Z (the planning session; the landing is 248 step 3, 09c1be7d)

9.2's "71 of 86 `person.enter` across segment A" is the count over [00:04:48, 03:45), which is segments A, B and C together; segment A as 9.1's own table bounds it holds 43 of 52. The ratio reproduces (82.7% against 82.6%), so the conclusion stands and the attribution does not.
