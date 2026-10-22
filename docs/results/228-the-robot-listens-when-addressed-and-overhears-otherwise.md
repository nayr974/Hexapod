# 228: the robot listens when addressed, and overhears otherwise

Box: gx10-1 (this file so far: step 0's census only; steps 1 to 3 are gx10-2's).
Brief: `docs/tasks/228-the-robot-listens-when-addressed-and-overhears-otherwise.md`.
Serves `docs/architecture/personality.md` section 2.5 (hearing), section 3.2
(openness) and section 3.3 (answering).

**Audit row moved by this push: NONE, deliberately.** A census measures the
system as it stands and changes nothing the robot does; sections 2.5, 3.2 and
3.3 keep their rows byte-identical to `origin/main`'s. The rows 228 will move
are named in section 1 and move when steps 1 to 5 land.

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
