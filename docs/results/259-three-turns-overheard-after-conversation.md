# 259: three of Ryan's turns went overheard right after a conversation

Box: **gx10-1** (the store, `~/.local/share/hexapod/hexapod.db`, opened
`mode=ro`). Brief:
`docs/tasks/259-three-turns-overheard-after-conversation.md`. A READ: no code
changed, no restart, nothing was sent to the live session. Every figure below
is **measured here** on gx10-1 between 15:23Z and 15:32Z on 2026-10-23 unless
it carries another provenance word; the box is `Etc/UTC` (`date -u`, read in
the same call as every sentence quoting a time).

Serves `docs/architecture/personality.md` **3.2** (openness) and **3.3**
(answering first). **No audit row moved on this push and none should**: this
is a read of rows the 228 landing already produces, and nothing the robot does
changed.

**pytest: ABSENT, and the reason is the brief's own** — this span is a store
read, there is no code change, and there is no claim here a pytest could be
evidence about. Nothing was run with or without `-m "not live"`.

---

## 0. The answer, first

**No. There is no model in this classification and no "time since last
conversation" input anywhere in it.** The three turns were marked `overheard`
because the addressing state machine had already been put back to `closed`
before each of them arrived, and from `closed` a voice turn opens a
conversation only if it carries the wake name
(`brain/src/brain/social/addressing.py:374-384`, read 2026-10-23 15:2xZ).
Two of the three were closed by **`departure`** — perception published a
`person.leave` for `id:Ryan` **7 ms** before the close, while he was standing
there mid-answer — and the third by **`silence`**, the 20 s reply window
expiring after a remark the robot had started.

The gap was never long. **1.462 s** passed between the robot finishing its
sentence and the first of the three turns. From Ryan's side the conversation
was continuous; from the state's side it had been over for 10.9 s.

---

## 1. Step 1: the morning's transition rows

### 1.1 The window, both bounds

His morning is `America/Los_Angeles`, PDT (UTC−07:00) on 2026-10-23, so
06:00–12:00 local is **13:00:00Z–19:00:00Z requested**. `date -u` in the same
call read `Fri Oct 23 03:28:43 PM UTC 2026`, so the tail is in the future and
the **effective bound is `2026-10-23T13:00:00Z` to `2026-10-23T15:28:43Z`**,
capped at `now`. Every count below is over the effective bound. ISO cutoffs are
ISO strings against the `ts` TEXT column; `$.at` was never filtered on.

### 1.2 The event name, censused before anything was counted

```sql
SELECT COALESCE(json_extract(json,'$.event'),'<<NULL>>') AS event, COUNT(*) AS n
FROM ledger GROUP BY 1 ORDER BY (event='<<NULL>>') DESC, n DESC LIMIT 40;
```

2,800,088 ledger rows all time, every one `json_valid(json)=1`. Largest named
bucket `body.pose` **1,157,599**; the NULL-event bucket is **112,888**, which
is *not* the largest, and censusing it on the second key accounts for it:

```sql
SELECT COALESCE(json_extract(json,'$.job'),'<<ALSO NULL>>') AS job, COUNT(*) n
FROM ledger WHERE json_extract(json,'$.event') IS NULL GROUP BY 1 ORDER BY n DESC;
```

→ `<<ALSO NULL>>` 71,164, `mind_soma` 11,357, `mind_drives` 11,357,
`mind_mood` 7,491, `mind_taste` 5,481, `mind_agenda` 4,604, the rest smaller.
The name this brief needs exists and is spelled once:

```sql
SELECT json_extract(json,'$.event') AS event, COUNT(*) n, MIN(ts), MAX(ts)
FROM ledger WHERE json_extract(json,'$.event') LIKE '%addressing%' GROUP BY 1;
```

→ **`social.addressing`, n=109 all time, first `2026-10-22T17:39:33.862Z`**,
last `2026-10-23T15:24:56.412Z` at the time of reading (107 two minutes
earlier; the robot is live and writing, which is why every count here carries
its reading time). Writer `brain.turn.gates`, source `social` on all of them.

### 1.3 The rows

```sql
SELECT ts, json_extract(json,'$.from')   AS frm,
           json_extract(json,'$.to')     AS t_o,
           json_extract(json,'$.reason') AS reason,
           json_extract(json,'$.roster') AS roster,
           json_extract(json,'$.who')    AS who,
           json_extract(json,'$.token')  AS token,
           json_extract(json,'$.chars')  AS chars,
           json_extract(json,'$.overheard') AS overheard
FROM ledger
WHERE json_extract(json,'$.event')='social.addressing'
  AND ts >= '2026-10-23T13:00:00Z' AND ts < '2026-10-23T15:28:43Z'
ORDER BY ts;
```

**28 rows, and the first is at 15:07:02.786Z.** Between 13:00:00Z and
15:07:02Z the window holds **zero** `social.addressing` rows — and zero `turns`
rows of any source. The robot and Ryan were not in a conversation for the first
2 h 7 min of the window. The whole episode is 21 minutes long.

| ts (UTC) | from → to | reason | roster | who | token | chars |
|---|---|---|---|---|---|---|
| 15:07:02.786 | closed → opening | arrival | | Ryan | | 0 |
| 15:08:26.121 | opening → open | name | fresh | speaker_1 | robot | 17 |
| **15:08:39.927** | **open → closed** | **departure** | | speaker_1 | | 0 |
| 15:11:04.395 | closed → opening | remark | | | | 0 |
| 15:11:04.396 | opening → opening | remark | | | | 0 |
| 15:12:16.081 | opening → closed | silence | | | | 0 |
| 15:12:16.145 | closed → opening | remark | | | | 0 |
| 15:12:16.145 | opening → opening | remark | | | | 0 |
| 15:12:31.113 | opening → closed | departure | | | | 0 |
| 15:13:37.449 | closed → opening | remark | | | | 0 |
| 15:13:58.450 | opening → closed | silence | | | | 0 |
| 15:14:59.023 | closed → opening | remark | | | | 0 |
| 15:15:05.214 | opening → opening | remark | | | | 0 |
| **15:15:26.840** | **opening → closed** | **silence** | | | | 0 |
| 15:15:51.382 | closed → open | name | fresh | speaker_1 | reachy | 39 |
| 15:15:55.654 | open → closed | departure | | speaker_1 | | 0 |
| 15:20:44.243 | closed → opening | remark | | | | 0 |
| 15:20:44.469 | opening → opening | remark | | | | 0 |
| 15:21:06.506 | opening → closed | silence | | | | 0 |
| 15:23:29.060 | closed → opening | remark | | | | 0 |
| 15:23:29.180 | opening → opening | remark | | | | 0 |
| 15:23:49.986 | opening → closed | silence | | | | 0 |
| 15:23:59.296 | closed → opening | remark | | | | 0 |
| 15:24:56.412 | opening → closed | departure | | | | 0 |
| 15:27:10.022 | closed → opening | remark | | | | 0 |
| 15:27:10.365 | opening → opening | remark | | | | 0 |
| 15:27:19.449 | opening → open | reply | fresh | speaker_1 | | 37 |
| 15:28:14.575 | open → closed | departure | | speaker_1 | | 0 |

The last two rows post-date the brief and are included because they are in the
effective window; §2.2 separates them from Ryan's complaint.

### 1.4 Counts by reason, window beside the unbounded control

```sql
SELECT json_extract(json,'$.reason') AS reason,
       SUM(CASE WHEN ts >= '2026-10-23T13:00:00Z'
                 AND ts <  '2026-10-23T15:28:43Z' THEN 1 ELSE 0 END) AS n_window,
       COUNT(*) AS n_all_time
FROM ledger WHERE json_extract(json,'$.event')='social.addressing'
GROUP BY 1 ORDER BY n_window DESC;
```

| reason | n in window | n all time |
|---|---|---|
| remark | 14 | 54 |
| silence | 5 | 32 |
| departure | 5 | 12 |
| name | 2 | 5 |
| arrival | 1 | 5 |
| reply | 1 | 2 |
| **decay** | **0** | **1** |
| mute | 0 | 0 |
| dismissal | 0 | 0 |
| wake | 0 | 0 |

Denominator: 28 of 109. `mute`, `dismissal` and `wake` are **absent as values,
not zero counts** — they do not appear in the `GROUP BY` at all, so the
all-time figure for each is 0 of 109 rows ever written since
2026-10-22T17:39:33Z, which is a 21.9-hour population and not a long one.
`decay` fired **once ever and not in this window**, which matters in §3.

**Nine of the eleven closes in the window were `departure` or `silence`, and
five `departure` closes landed inside one 21-minute conversation.**

### 1.5 The close with no row at all, reported ABSENT

A restart puts the state back to `closed` and writes **no transition row**
(`addressing.py:180-191`: "CLOSED, with nobody. What a restart restores,
always"). The brain's `MainPID` is 4061368, `ExecMainStartTimestamp=Fri
2026-10-23 14:55:51 UTC` (`systemctl --user show brain`, read 15:25:28Z), and
the ledger agrees: `brain_started` at `2026-10-23T14:55:52.729Z`, with
`tick_started` at `14:55:56.395Z`. Seven `brain_started` rows precede it today
(00:04:48, 02:16:00, 02:16:46, 02:25:28, 05:10:10, 10:45:44, 14:55:52).

So there is an eleventh close in the window — **at 14:55:52Z, by restart, and
it is unfindable in `social.addressing` by construction**. It is reported here
as ABSENT-with-reason rather than as a zero. It is not one of the three turns'
closes: all three have a named close within 20 s of them (§2.3).

---

## 2. Step 2: his turns, and the three placed against the closes

### 2.1 The population and its per-source breakdown

`role='user'` is not Ryan's turn. His are `source IN ('voice','web')`;
`overheard` is counted separately; `social` and `presence` are the robot's own
paths and NULL is every internal one (CLAUDE.md, incidents 163).

```sql
SELECT COALESCE(source,'<<NULL>>') AS source, COUNT(*) n, COUNT(DISTINCT session_id) s
FROM turns WHERE ts >= '2026-10-23T13:00:00Z' AND ts < '2026-10-23T15:28:58Z'
GROUP BY 1 ORDER BY n DESC;
```

| source | n | sessions |
|---|---|---|
| `<<NULL>>` | 14 | 2 |
| `voice` | 6 | 1 |
| `overheard` | 4 | 1 |
| `social` | 1 | 1 |
| `presence` | 1 | 1 |

26 turns over 2 sessions. Sessions were censused before the rows were read as a
series:

```sql
SELECT session_id, COUNT(*) n, MIN(ts), MAX(ts),
       GROUP_CONCAT(DISTINCT COALESCE(source,'NULL'))
FROM turns WHERE ts >= '2026-10-23T13:00:00Z' AND ts < '2026-10-23T15:28:58Z'
GROUP BY 1 ORDER BY 2;
```

→ `reachy` n=20 (15:07:02.787 … 15:28:06.523; `presence,NULL,voice,overheard,social`)
and `reachy-iv` n=6 (all NULL, the inner voice). **No bench session is present
in this window**, so the bench exclusion removes 0 of 26 rows; `reachy-iv` is
excluded from every figure about his turns because none of its rows is a
`voice`, `web` or `overheard` row.

`web` contributes **0 of 6** of his turns in the window: every turn of his was
spoken.

### 2.2 The three turns, bounded by the brief's own clock

```sql
SELECT ts, source, session_id, turn_seq, role, speaker, length(text) AS len_text, run_id
FROM turns
WHERE ts >= '2026-10-23T13:00:00Z' AND ts < '2026-10-23T15:28:43Z'
  AND source IN ('voice','overheard')
ORDER BY ts;
```

Four `overheard` rows sit in the effective window, and Ryan reported **three**.
The discriminator is a stamp, not a judgement: brief 259 landed on origin at
`2026-10-23T08:21:59-07:00` = **15:21:59Z**
(`git log -1 --format='%H %cI' origin/main -- docs/tasks/259-...md` →
`929d42cc`, read 15:29:22Z), so his complaint predates 15:21:59Z. Exactly three
`overheard` turns precede that stamp, and the fourth is 5 minutes later than
the brief that asks about them.

| turn_seq | ts (UTC) | source | speaker | `length(text)` | in his complaint |
|---|---|---|---|---|---|
| 8901 | 15:08:50.804 | overheard | speaker_1 | 7 | **yes** |
| 8902 | 15:08:59.368 | overheard | speaker_1 | 7 | **yes** |
| 8905 | 15:15:38.874 | overheard | speaker_1 | 27 | **yes** |
| 8908 | 15:26:56.383 | overheard | speaker_1 | 24 | no — after 15:21:59Z |

No text is quoted anywhere in this file; `length(text)` is the only reading
taken of it.

All-time control: `SELECT COUNT(*) FROM turns WHERE source='overheard'` → **31**
(read 15:29:08Z). 16 of those are from 2026-09-13 to 2026-09-15 and predate the
228 landing; 11 are a cluster at `2026-10-23T00:53:59`–`01:29:41Z`
(2026-10-22 17:53–18:29 PDT, his evening, not this morning); 4 are this
window's. So **this morning's four are 4 of 31 ever**, and the 228 behaviour has
produced 15 in 21.9 hours.

### 2.3 Each turn against its close, and against the sound in the room

`spoken_ms` is produced audio, so the robot's speech ended at the assistant
turn's `ts` plus its `spoken_ms`. Gaps are epoch arithmetic on the ISO stamps
(`bench`-free python, `/home/ryan/b259/scratch/gaps.py`), never `date -d`.

**Turn 8901 — 15:08:50.804Z, `length(text)`=7.**
Preceding close: **`2026-10-23T15:08:39.927Z`, `open → closed`, reason
`departure`, who `speaker_1`. Gap 10.877 s.**
The robot's last sentence was assistant turn 8900, `ts` 15:08:41.022Z,
`spoken_ms` 8320, `chunks` 2, `speech_outcome` `spoken` → it stopped talking at
**15:08:49.342Z**, so he spoke **1.462 s** after the robot finished. The close
had landed **1.095 s before the robot even began that sentence.**

**Turn 8902 — 15:08:59.368Z, `length(text)`=7.**
Same preceding close, `15:08:39.927Z` `departure`. **Gap 19.441 s**, and
**10.026 s** after the robot stopped talking.

**Turn 8905 — 15:15:38.874Z, `length(text)`=27.**
Preceding close: **`2026-10-23T15:15:26.840Z`, `opening → closed`, reason
`silence`. Gap 12.034 s.** The robot's last sentence was assistant turn 8904,
`ts` 15:15:05.205Z, `spoken_ms` 15320, `chunks` 5 → it stopped at
**15:15:20.525Z**, so he spoke **18.349 s** after it finished. §4.2 is why the
20 s window had already run out 6.3 s before that.

**Turn 8908 (not his three) — 15:26:56.383Z, `length(text)`=24.** Preceding
close `15:24:56.412Z` `departure`, **gap 119.971 s**.

`tts_trace` rows corroborate the ends at `15:08:45.875Z` (run
`rc786a68f7e4a`), `15:15:19.067Z` (`ra3c82040c127`) and `15:16:35.965Z`
(`rbf0945750ae1`); 8 rows in 15:05–15:28:30Z, read for `ts` and `run_id` only
and never for `$.clauses`.

---

## 3. Step 3: what the `departure` closes were reading

### 3.1 The brief's path does not exist, and `best_f` is one level up

The brief asks for `$.gaze_decision.best_f`. **`$.gaze_decision` is absent from
this store: 0 rows, all time.**

```sql
SELECT json_extract(json,'$.event'), COUNT(*) FROM ledger
WHERE json_type(json,'$.gaze_decision') IS NOT NULL GROUP BY 1;   -- 0 rows
SELECT json_extract(json,'$.event') AS event, COUNT(*) n FROM ledger
WHERE json_type(json,'$.best_f') IS NOT NULL GROUP BY 1 ORDER BY n DESC;
```

→ `social.gaze_policy` **2,079** rows carry a top-level `$.best_f`, of 25,336
`social.gaze_policy` rows all time. The zero was checked with `json_type` in
the same query, per the rule. The key list with its types, taken off the newest
such row (`2026-10-23T15:31:18.339Z`): `bearing_deg` real, `best_band` text,
`best_f` real, `best_who` text, `dwell_s` real, `event` text, `from` text,
`policy` text, `present_n` integer. **`follow_f` is not on the row at all** — 0
of 44 rows in 15:07–15:17Z — because `step_tick` takes it as an argument and the
caller passes the constant: `moment.py:3120` passes `follow_f=rows.FOCUS_FOLLOW_F`,
and `brain/src/brain/social/rows.py:609` reads
`FOCUS_FOLLOW_F = 0.6          # >= this: an active conversation`.

### 3.2 `best_f` goes to exactly 0.0 on the tick that closes

44 `social.gaze_policy` rows in 15:07:00–15:17:00Z, all 44 with a non-null
`best_f`. Six of them read **exactly `0.0`**, and each sits within
milliseconds of a close:

| `best_f`=0.0 at | the close it sits on | Δ |
|---|---|---|
| 15:08:39.926 | 15:08:39.927 `departure` | 1 ms |
| 15:09:46.589 | (no close; state was already closed) | — |
| 15:10:36.144 | (no close) | — |
| 15:12:31.112 | 15:12:31.113 `departure` | 1 ms |
| 15:13:23.264 | (no close) | — |
| 15:15:55.654 | 15:15:55.654 `departure` | 0 ms |

Every other reading in those ten minutes is between **0.7789 and 1.0** — never
once in the band `0 < best_f < 0.6` that a `decay` close needs. That is why
`decay` is 0 of 28 in the window and 1 of 109 all time: on the ticks where the
figure was low it was low because the person was *unreadable*, and
`step_tick`'s precedence takes `departure` first (`addressing.py:536-556`:
mute, then departure, then silence, then decay), so the decay branch is never
reached on a 0.0 tick. **`decay` is not the answer to Ryan's question and the
brief's step-3 `decay` branch is ABSENT for this morning.**

### 3.3 `person.leave` is the row, and it is the same person coming back

```sql
SELECT ts, json_extract(json,'$.event') AS event, source, writer
FROM ledger
WHERE ts >= '2026-10-23T15:05:00Z' AND ts < '2026-10-23T15:22:00Z'
  AND json_extract(json,'$.event') IN
      ('person.enter','person.leave','person.attentive_flip','in_view','room_now')
ORDER BY ts;
```

36 rows, all `writer=perception.room`, `source=perception`. **`in_view` and
`room_now` are ABSENT as event names in this store — 0 rows all time**, so the
brief's `in_view` half has no subject and is reported absent rather than as a
zero. The all-time control for the names that do exist:
`person.attentive_flip` 11,293, `person.enter` 6,522, `person.leave` 2,903.

The decisive row is **`person.leave` at `2026-10-23T15:08:39.920Z`**, carrying
`identity: "Ryan"`, `key: "id:Ryan"`, `pid: "450ed9"`, `present_s: 105.707`.
The addressing `departure` close is at `15:08:39.927Z` — **7 ms later**.

And he did not leave. `pid 450ed9` is back **13.513 s later** at
`15:08:53.433Z` with `key: "id:Ryan"`, `pid: "450ed9"`,
`retired_from: "anon:450ed9"` — a track re-key, not an arrival (CLAUDE.md:
most `person.enter` rows are re-keys). Six `person.leave` rows for
`id:Ryan`/`pid 450ed9` in 15:06–15:16Z, each followed by a re-mint of the same
`pid` within seconds:

| `person.leave` | `present_s` on the leave | same `pid` re-enters | gap |
|---|---|---|---|
| 15:08:39.920 | 105.707 | 15:08:53.433 | 13.513 s |
| 15:09:46.561 | 166.910 | 15:09:48.287 | 1.726 s |
| 15:10:36.138 | 48.524 | 15:10:44.183 | 8.045 s |
| 15:12:30.802 | 331.158 | 15:12:32.861 | 2.059 s |
| 15:13:23.261 | 51.399 | (next enter 15:15:57.515) | 154.254 s |
| 15:15:55.648 | 536.002 | 15:15:57.515 | 1.867 s |

Payload shapes over the 17 `person.enter`/`person.leave` rows in
15:06–15:17Z: 9 of shape `{at,event,identity,key,pid,retired_from}`, 6 of
`{at,event,identity,key,pid,present_s}`, 2 of `{at,event,identity,key,pid}`.
No coordinates are quoted from any of them.

**So `departure` is the name of a detection gap, not of a person leaving.** The
room emptied, in the roster, five times during one 21-minute conversation, and
each time the conversation ended with it.

### 3.4 `silence` on an OPENING: the robot had opened, and he replied late

The third turn's close is `silence` on an `opening`, which is the brief's third
branch, and the brief's reading of it holds exactly. The `opening` was entered
by `remark` at `15:14:59.023Z` and re-stamped by `remark` at `15:15:05.214Z`;
`REPLY_WINDOW_S = 20.0` (`addressing.py:70`, RYAN-DECISIONS 94) puts the
window's end at ≈`15:15:25.21`, and the close is at `15:15:26.840Z`, 1.6 s
later — one tick. His turn arrived at `15:15:38.874Z`, **12.034 s past the
close and 33.66 s past the stamp.** The robot had opened, nobody replied in
time, and the next thing said was judged against `closed`.

---

## 4. The mechanism, checked at source rather than inherited

Read in the **live tree** (`/home/ryan/Repos/Hexapod`, read-only) on
2026-10-23 between 15:23Z and 15:32Z.

### 4.1 One reading applies: the file has not moved

`brain/src/brain/social/addressing.py` is blob **`4580fad14d5c755980b75a073162113ca5ae9528`**
in all three of tree `f7344168` (the planning session's reading), the live
tree's HEAD `c32ce172ed26255d000dab5f069de56fa54fcd6b`, and `origin/main`
`929d42cc4791c27c89630d46769fa42528ff3ea6`; `git hash-object` on the live
worktree file returns the same blob and `git status --porcelain` for that path
is empty. **The file did not change between `f7344168` and the live tree, so
there is one reading and it is the one that governed this morning's rows.** The
last commit to touch it is `34701017`.

### 4.2 Clause by clause

| the brief's clause | verdict | `file:line` |
|---|---|---|
| no model in the classification | **holds** | `addressing.py:1-9` ("no IO, no clock and no model call in it"); `step_voice` is six ordered predicates over arguments, `addressing.py:333-459` |
| no "time since last conversation" input | **holds** | `Addressing`'s fields are `state, who, since, opened_by, token, overheard, spoke_at` (`addressing.py:112-146`); the only clock input to `step_voice` is `now`, used solely by `window_left`. There is no "time since last conversation" field and nothing computes one |
| an OPEN conversation closes only by `decay`, `departure`, `mute` or a confirmed `dismissal` | **holds** | `step_tick` closes on `muted` (`:539-540`), `not present` (`:541-542`), the expired window (`:544-546`) and `best_f < follow_f` with `state.open` (`:548-554`); `step_voice` closes on a confirmed dismissal (`:398-407`, the `_close` at `:399-407`). The silence clause is reachable from OPEN *in form*, but see the next row |
| `silence` closes only an OPENING | **holds, and the guard is in `window_left`** | `window_left` returns `None` unless `self.opening` (`addressing.py:168-178`), and `step_tick`'s silence clause fires only on `left is not None` (`:544-546`). From OPEN the window is always `None`, so `silence` cannot fire. The `silence` close inside `step_voice` (`:428-430`) is likewise inside the `state.opening` branch, entered at `:412` |
| from CLOSED only the name opens, so a turn without it is `overheard` | **holds for a voice turn** | the name is the only unconditional opener in `step_voice` (`:374-384`); from CLOSED with no name, no confirmed dismissal and a `fresh` roster the fall-through is `admit=False, overhear=True` (`:453-459`). The qualifier: `step_arrival` (`:462-474`), `step_wake` (`:477-491`) and `step_robot_spoke` (`:494-511`) also open from CLOSED, but none of them is a voice turn, so the clause is true as asked |
| `decay` is "his gaze figure `best_f` below `follow_f`" | **holds in code, ABSENT in this morning's rows** | `addressing.py:548-554`; 0 of 28 window rows, 1 of 109 all time (§1.4). The reason is §3.2 |

**One clause of the brief is wrong, and it is a data path, not a mechanism:**
`$.gaze_decision.best_f` does not exist in the store (§3.1). `best_f` is a
top-level key on `social.gaze_policy` and `follow_f` is nowhere on a row.

### 4.3 The 228 callerless-entry-point finding **no longer holds**

Results 228 step 1 (relayed, 2026-10-22) found `step_arrival`, `step_wake`,
`step_robot_spoke` and `step_tick` with no production callers, leaving 7 of 9
transition reasons unreachable. **That was repaired by `ee33fd7d` ("228 step 1b:
the four unwired transition producers, driven from their events"), committed
2026-10-22 16:10:16 −0700 and an ancestor of `f7344168`, of the live HEAD
`c32ce172` and of `origin/main`** (`git merge-base --is-ancestor`, three for
three, read 15:24:16Z). Grepped with `tests/` and `bench/` excluded, each has a
production caller and the chain reaches `_lifespan`:

* `step_voice` ← `gates.py:2756`
* `step_arrival` ← `gates.py:2969` (`GateStack.note_arrival`) ← `app.py:3116`
  (`Brain._addressing_arrival`) ← `app.py:4222` (`addressing_arrival=`) ←
  `mind_loop/loop.py:1243-1245`, on the arrival wake
* `step_robot_spoke` ← `gates.py:2998` (`note_robot_spoke`) ← `app.py:3104` ←
  `app.py:3091` (`bind_addressing(robot_spoke=…)`) ← `app.py:3414`
  (`_bind_social_addressing(self.social_moment_task)`); the moment end is
  `moment.py:3066-3070` (`_note_spoke`) called from `moment.py:3029`
* `step_tick` ← `gates.py:3032` (`note_tick`) ← `app.py:3098` ← the same bind
  at `app.py:3091`/`3414`; the moment end is `moment.py:3113-3121`
  (`_tick_addressing`) called from `moment.py:2335`
* `step_wake` ← `gates.py:3074` (`note_wake`) ← `gates.py:2163`, on a `web`
  trigger. Its touch half is recorded unreachable by design at
  `gates.py:3057-3066`, not wired

The rows prove the wiring independently of the grep: `arrival` 1, `remark` 14,
`silence` 5, `departure` 5 in this window (§1.4) are rows **only** these four
producers can write. Note `note_tick` is also a name in
`body/src/body/motion/health.py:197` and `body/src/body/motion/manager.py:1250`
— a different subject in a different component, excluded from the census above.

**All four gate methods return early when `addressing_mode == MODE_OFF`**
(`gates.py:2966, 2995, 3029, 3071`). The knob is `BRAIN_GATE_ADDRESSING`
(`gates.py:551`) and its default is `MODE_ENFORCE` (`gates.py:436`). It is
**not set in the running child's environ** (pid 4061374,
`/home/ryan/Repos/Hexapod/.venv/bin/python3 …/brain`, read 15:25:37Z; the
parent 4061368 is the `uv run` wrapper), so the live mode is `enforce` and
every close above was taken by the enforcing path.

**So the brief's warning is answered the other way: the closes it names can
all fire now, and the answer to Ryan does not change shape — it sharpens.**
Before `ee33fd7d` the state closed only on a dismissal phrase or a restart;
since it, a single tick with an empty roster closes a live conversation.

### 4.4 The finding this read turned up: `spoke_at` is the START of the robot's speech

`addressing.py` says in two places that the reply window is measured from the
end of the robot's speech — `:66-68` ("The window is measured from the END OF
THE ROBOT'S SPEECH and not from the turn's terminal state") and `:107-109`
("`spoke_at` is when the robot's own speech ENDED"). **The producer stamps it
at the start.** `moment.py:3029` calls `self._note_spoke(decision)` and the
comment above it says so deliberately: "**BEFORE THE AWAIT AND NOT AFTER**,
which is deliberate and is the opposite of what 'where the reply finishes'
first suggests"; `_note_spoke`'s own docstring is "Tell the addressing state
machine the robot is **about to speak**" (`moment.py:3057`).

Measured consequence in this window, from the rows: the `remark` row at
`15:15:05.214Z` is 9 ms after assistant turn 8904's `ts` of `15:15:05.205Z`,
and that turn's `spoken_ms` is 15320. So **4.68 s of the 20 s window remained
by the time the robot stopped talking.** Assistant turn 8907 (`ts`
15:16:03.285Z, `spoken_ms` 41790, `chunks` 11) is worse arithmetic: a window
based at its start expires **21.79 s before the robot finishes its own
sentence**. Nine assistant turns with a `spoken_ms` sit in the window; their
`spoken_ms` runs 5,780–41,790 ms.

Two files in one tree state opposite things about one field. This is a finding,
not a change: nothing here was edited.

---

## 5. Step 4: the answer to Ryan, in plain words

Nothing fed a model, and no "time since last conversation" was consulted,
because neither exists in this path. What marked those three turns `overheard`
is a small state machine with four writable closes, and it had already shut the
conversation before each turn arrived. For the two turns at **15:08:50.804Z**
and **15:08:59.368Z** the row is
`social.addressing` at **`2026-10-23T15:08:39.927Z`, `open → closed`, reason
`departure`** — perception published `person.leave` for `id:Ryan` seven
milliseconds earlier, at `15:08:39.920Z`, and the same tracked person
(`pid 450ed9`) was back 13.5 s later as a re-key, so he never left the room; the
gaps are **10.877 s** and **19.441 s** after that close, and the first of them
is only **1.462 s** after the robot stopped speaking, which is the "directly
after active conversation" he described. For the turn at **15:15:38.874Z** the
row is `social.addressing` at **`2026-10-23T15:15:26.840Z`, `opening → closed`,
reason `silence`**, **12.034 s** before it: the robot had spoken first, its own
20 s reply window ran from the moment it *started* talking rather than the
moment it stopped (§4.4), so the window closed 6.3 s after it fell quiet and
his reply 18.3 s later met a closed state. In all three cases, from `closed`
only his wake name reopens a conversation, so a turn without the name is stored
as `overheard` and not answered — which is exactly what he saw, produced by a
room reading that blinks and a window that starts too early, not by a judgement
about him.

---

## 6. Instrument faults of my own, recorded

1. **`json_type(value)` over a `json_each` row errors on every string member.**
   `SELECT key, json_type(value) FROM json_each((SELECT json FROM ledger WHERE
   id=2681060))` → `Error: stepping, malformed JSON`, exit 1, on a row whose
   `json_valid` is 1 and `json_type(json)` is `object`. The cause is that
   `json_each`'s `value` for a text member is a bare SQL string, so
   `json_type('speaker_1')` parses it as JSON and fails — `SELECT
   json_type('speaker_1')` errors on its own. It cost four queries and I twice
   mis-attributed it (first to invalid JSON in the table: the control says 0 of
   2,800,088 rows are invalid; then to double encoding: 65,762 rows are
   `json_type='text'` but that is not this). **The right column is
   `json_each(...).type`**, and the key list in §3.1 was taken with it.
   The rule "the FIRST move on an unfamiliar surface is its key list with
   `type()` beside each" is a trap as written for any row with a string value.
2. **The brief's `$.gaze_decision.best_f` read 0 and I nearly reported it as a
   figure.** The `json_type` control in the same query is what caught it: the
   path is absent from the store entirely (§3.1). Read the path at the writer.
3. **The window's first count read as "a quiet morning" before I read the
   stamps.** 0 rows between 13:00Z and 15:07Z is not a quiet conversation, it is
   no conversation; the whole subject is a 21-minute episode and the "morning"
   framing in the brief covers 2 h 7 min of nothing. Every count here carries
   the effective bound for that reason.
4. **The `social.addressing` count moved under me**, 107 at 15:26Z and 109 at
   15:27Z, because the robot is live. Every count in this file carries its
   reading time; a figure quoted from this file later should be re-derived.

---

## 7. The gate on this file

`make lint` run unpiped from `/home/ryan/b259/wt` at 15:36:53Z with
`UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv`, `UV_NO_SYNC=1` and
`PYTHONPATH` over all four `src` dirs. **Exit 0.** `ruff check .` → `All checks
passed!`; `shadow_lint.py` → `661 files clean, from git ls-files`; and
verbatim:

```
record-check: 83 brief(s) and 73 results file(s) numbered 176+, 48 audit row(s), 37 mind/social knob(s), 45 section(s) in docs/architecture/personality.md
record-check: clean
```

**The denominator was read, not just printed:** this file is one of the 73,
confirmed by `git ls-files docs/results/259-three-turns-overheard-after-conversation.md`
returning the path (exit 0) from the worktree at 15:37:08Z, with 253 tracked
files under `docs/results/` in all. The lint ran over a population that
includes the file under test.

Worktree `/home/ryan/b259/wt`, branch `res259`, cut from `origin/main`
`929d42cc4791c27c89630d46769fa42528ff3ea6` (fetched 15:32:10Z, and
`origin/main` read the same hash in that call). This file's own commit hash is
deliberately **not** quoted here: an earlier draft named `89ddabd5` and the
amend that added this very section invalidated it, which is the self-reference
trap. Read it from `git log` on `res259`. Nothing was pushed.

**A gap of mine, recorded:** the worktree-`uv run` rule asks for the four
`.pth` sha256s **before and after** every gate, and I took only the after
reading (15:37:08Z: `_editable_impl_body` `ecf7a632`, `_editable_impl_brain`
`74a52cf0`, `_editable_impl_mind` `30109e33`, `_editable_impl_perception`
`52d413a5`, plus `_virtualenv.pth` `69ac3d8f`). The only positive evidence
that nothing was rebuilt is negative: `Creating virtual environment` does not
appear in the lint output, and `UV_NO_SYNC=1` was set. **A single after
reading cannot distinguish "unchanged" from "changed to this", so the
assertion the rule asks for is ABSENT for this span**, not satisfied.
