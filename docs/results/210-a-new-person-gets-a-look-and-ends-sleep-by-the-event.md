# Results 210: a new person gets a look, and ends sleep, by the EVENT, not by a greeting

Brief: `docs/tasks/210-a-new-person-gets-a-look-and-ends-sleep-by-the-event-not-by-a-greeting.md`
(the planning session, 2026-10-16), from Ryan's 18:1xZ complaint.
Box: gx10-1 for section 1 (the store, read-only) — **gx10-2 adds sections 2 and
later**; nothing below is theirs and nothing below proposes the fix as decided.
Author: gx10-1, 2026-10-16.

**Serves `docs/architecture/personality.md` sections 3.1 and 3.3** and the rest
paragraph of section 5. **No row of `personality.md` moved by this section and
none should yet**: the brief puts the 3.1 row and the 3.3 prose at step 4, after
gx10-2's code is green. Section 14's `Dated` line is left exactly as it was.

**PROVENANCE.** Every figure carries a mark.
*(measured here)* = measured by me in this session against the live store,
read-only, with the query printed beside it.
*(proc read)* = read from `/proc/<pid>/environ` on this box, this session.
*(source read)* = read by me at **`origin/main`** via `git show`, never from the
live checkout (which is a deployment pointer and was behind today).
*(relayed)* = quoted from the brief and **not** re-measured by me.
Nothing below is marked measured unless its query is printed.

Store access throughout:
`sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)`.
**Kinds, counts and latencies; no text.** No transcript, clause, scene text,
intent, agenda id, agenda subject, `Item.ident()`, bearing, bbox, yaw, pose
value, landmark, embedding or per-person cosine appears below, by construction.
Person labels were used only to FILTER: the one enrolled identity in the window
is called **the enrolled resident** throughout, and the one other label family
is reported only as a count of distinct others (§2.1).

**THE WINDOW IS DECLARED, NOT DEICTIC.** Every figure is over
**`ts >= '2026-10-16T00:00:00'` and `ts < '2026-10-16T18:45:00'`**, written
without a trailing `Z` to avoid the boundary-second trap. The cutoff is not
decoration: the store is live and `brain.body.rest_watch` added a row *while I
was reading it* (a first pass counted 261 `body.rest` rows and a second 262).
At the declared cutoff the count is **260**. A figure here reproduces to the row
only at that bound.

## 0. What this section claims, and what it does not

1. **The brief's own arrival filter over-counts by 3.5x, and the error is
   structural, not noise.** `person.enter`/`person.reappear` "on the `id:`
   rung" is **87 rows** — but **71 of those 87 were emitted on the `anon:`
   rung and redirected to `id:` at write time**, and **62 of the 87 fired while
   the enrolled resident was already present**. The leave-gated arrival count
   is **25** (§2).
2. **"The robot was resting at every arrival" is REFUTED.** It was `resting`
   at **2 of 25** arrivals. At the arrival nearest Ryan's complaint it was
   **awake** (`resting=False`, `depth=0.0`) on a rest row **17.2 s** old (§3).
3. **`BRAIN_MIND_PRESENCE_WAKES=1`**, live, from the brain child's own environ
   (§4).
4. **8 `presence` turns against 25 leave-gated arrivals** = **0.320 per
   arrival**; the 8 `arrival:*` wake rows match the 8 turns exactly, and
   **none fired after 16:15:34** (§5).
5. **The latency the brief asks for is UNMEASURABLE from the store as a gaze
   latency.** No row family records a gaze TARGET as EXECUTED. What I can
   measure, and label as what it is, is the **policy-decision** latency: the
   arrival row to the first `social.gaze_policy` row naming him. Three of
   those, and all 24, are in §6.
6. **That measurement partly REFUTES the brief's mechanism for Ryan
   specifically.** The brief predicts a first look "30 to 90 s later" from
   `CHECKIN_S`. Measured, the policy named him at a **median of 1463 ms** over
   24 arrivals (§6.3). `render` is why, and it is in the brief's own citation
   (§6.4). The complaint is real and §7 says which measured quantity is
   consistent with it — but it is **not** the `CHECKIN_S` path.
7. Four instruments read in a way that would have produced a wrong number, and
   each is named with the control that caught it (§8).

It does not build, test, restart, publish, claim a receipt, or write anything in
`/home/ryan/Repos/Hexapod`. The only file written by this work is this one, in
the worktree `/dev/shm/hx210`.

## 1. Censusing the columns before filtering on them

The brief says census first. The writer census over the window *(measured
here)*:

```sql
select writer, source, count(*) n, min(ts), max(ts) from ledger
 where ts >= '2026-10-16T00:00:00' and ts < '2026-10-16T18:45:00'
 group by 1,2 order by n desc;
```

47 (writer, source) pairs. The arrival family is **one** writer:

```sql
select writer, json_extract(json,'$.event') ev, count(*) n from ledger
 where ts >= '2026-10-16T00:00:00' and ts < '2026-10-16T18:45:00'
   and json_extract(json,'$.event') like 'person.%'
 group by 1,2 order by n desc;
```

| writer | event | n |
| --- | --- | --- |
| `perception.room` | `person.attentive_flip` | 474 |
| `perception.room` | `person.enter` | 98 |
| `perception.room` | `person.leave` | 38 |
| `perception.room` | `person.identity_resolved` | 23 |
| `perception.room` | `person.reappear` | 16 |
| `perception.room` | `person.key_migrated` | 7 |
| `perception.room` | `person.minted` | 2 |

There is **no `perception.people` writer** in the window; the arrival rows are
`perception.room`'s. Two traps the brief warns about were live here and both
were paid by censusing rather than guessing: the event is `person.enter`, not
the writer's name, and the key I filter on is `$.key`, whose census is §2.

## 2. His arrivals, by hour — and why the brief's filter is the wrong
denominator

### 2.1 The rung census, which is where the count goes wrong

```sql
select json_extract(json,'$.event') ev,
       substr(json_extract(json,'$.key'), 1, instr(json_extract(json,'$.key'),':')-1) rung,
       count(*) n,
       sum(case when json_extract(json,'$.identity') is null then 1 else 0 end) identity_null,
       sum(case when json_extract(json,'$.retired_from') is not null then 1 else 0 end) redirected
  from ledger
 where ts >= '2026-10-16T00:00:00' and ts < '2026-10-16T18:45:00'
   and writer='perception.room'
   and json_extract(json,'$.event') in ('person.enter','person.reappear')
 group by 1,2 order by n desc;
```

*(measured here)*

| event | rung | n | `identity` IS NULL | `retired_from` set |
| --- | --- | --- | --- | --- |
| `person.enter` | `id:` | 71 | **71** | **71** |
| `person.enter` | `tr:` | 27 | 27 | 0 |
| `person.reappear` | `id:` | 16 | 0 | 0 |

**Distinct labels in the window** *(measured here; labels hashed in my scratch,
never printed)*: exactly **one** `id:`-rung key, exactly **one**
`$.identity` value, exactly **one** `$.pid` on any `id:` row. **Distinct other
people with a resolved identity: 0.** So on this day the `id:` rung *is* the
enrolled resident and the filter needs no name — but it also needs a correction,
twice over:

**(a) None of the 71 `id:` enters was emitted on the `id:` rung.** All 71 carry
`retired_from` on the `anon:` rung, and `retired_from` is a **write-time
redirect stamp**, not an arrival property: *(source read,
`brain/src/brain/row_keys.py:567-572` at `origin/main`)* "`_ledger_event`
(`room.py`) passes every emitted event's `key` through the redirect map and
stamps the original spelling into `retired_from`". The row that says `id:` was
emitted saying `anon:`. Consistently, `$.identity` is **NULL on all 71** — at
emission the entity had no name. That matters for ruling 2's reachability:
*(source read, `perception/src/perception/people.py`, `_maybe_enter`)* the
arrival wake is guarded by `if entity.identity:`, so **the wake was not reached
on any of the 71**.

**(b) 62 of the 87 fired while he was already in the room.** Gating the stream
on his own `person.leave` rows:

```sql
select ts, json_extract(json,'$.event') ev from ledger
 where ts >= '2026-10-16T00:00:00' and ts < '2026-10-16T18:45:00'
   and writer='perception.room'
   and json_extract(json,'$.event') in ('person.enter','person.reappear','person.leave')
   and json_extract(json,'$.key') like 'id:%'
 order by ts, id;
```

then walking the stream with a `present` flag (`person.leave` clears it; an
enter/reappear sets it and counts as an arrival only if it was clear):

- **leave-gated arrivals: 25** *(measured here)*
- redundant enter/reappear rows while already present: **62**
- **25 + 62 = 87**, the full denominator, closed with no remainder.

### 2.2 The hourly table

Voice turns are the second source. The discriminator is `turns.source`, by
census *(measured here)* — `select source, count(*) from turns where ts >= ... group by 1`
gives `NULL` 152, `voice` 50, `social` 25, `presence` 8 — so:

```sql
select ts from turns
 where ts >= '2026-10-16T00:00:00' and ts < '2026-10-16T18:45:00'
   and role='user' and source='voice' order by ts;
```

A "voice episode" below collapses consecutive voice turns separated by less than
**600.0 s**, the same `PERSON_ENTER_REFRACTORY_S` the roster uses, and is
attributed to the hour of its **first** turn (which is why 03Z shows 7 turns and
0 episodes: that episode opened at 02:52).

| hour | `id:`-rung enter+reappear rows | **leave-gated arrivals** | voice user turns | voice episodes |
| --- | --- | --- | --- | --- |
| 00Z | 10 | 2 | 0 | 0 |
| 01Z | 5 | 2 | 0 | 0 |
| 02Z | 17 | 4 | 23 | 2 |
| 03Z | 11 | 2 | 7 | 0 |
| 04Z | 9 | 5 | 0 | 0 |
| 05Z | 1 | 0 | 0 | 0 |
| 06Z | 2 | 1 | 0 | 0 |
| 07Z | 10 | 3 | 0 | 0 |
| 08Z–14Z | 0 | 0 | 0 | 0 |
| 15Z | 1 | 1 | 6 | 1 |
| 16Z | 11 | 2 | 11 | 0 |
| 17Z | 2 | 0 | 2 | 1 |
| 18Z | 8 | 3 | 1 | 1 |
| **total** | **87** | **25** | **50** | **5** |

*(all measured here)*

### 2.3 Do the two sources agree? No, and the disagreement is the finding

**They cannot be averaged and they are not.** Three disagreements, each with its
own cause:

1. **`turns.speaker` is not a person.** Its distinct values in the window are
   **two** 9-character all-lowercase strings plus NULL; `$.identity` on the
   person rows is **one** 4-character capitalised string. Zero of 50 voice turns
   match the identity label as a string, casefolded, as a prefix or as a
   substring *(measured here)*. A reader who filters voice turns on the identity
   label gets a **clean zero** and concludes he never spoke. The join is
   `speaker_bindings`: `select distinct name from speaker_bindings` returns
   exactly **one** non-NULL value **all-time**, and it is the resident's label;
   **both** diariser slots bind to it, 29 of 30 bindings in the window, the
   30th with a NULL name but the same `$.pid` *(measured here)*. So **all 50
   voice turns are the enrolled resident's**, by the binding table and not by
   the speaker column. This is the "a name two components both spell" shape and
   it is routed through its owner here.
2. **05Z and 17Z disagree in opposite directions.** 05Z has 1 `id:` row and
   **0** leave-gated arrivals and 0 voice turns; 17Z has 2 `id:` rows, **0**
   leave-gated arrivals and 2 voice turns in 1 episode. A voice episode with no
   arrival means he was already present; an `id:` row with no leave-gated
   arrival means the same. The two sources are measuring **presence** and
   **utterance**, not arrival, and only the leave-gated column is an arrival
   count.
3. **The 8-hour hole is real on both sources.** 07:51:39 is the last `id:` row
   before 15:55:10, and there is no voice turn between 03:10:04 and 15:55:37
   *(measured here)*. Both sources say he was out of the house. That is the one
   place they agree without correction.

## 3. Was the robot `resting` at each arrival

The rest rows, by the brief's own address:

```sql
select ts, json_extract(json,'$.resting') resting, json_extract(json,'$.depth') depth,
       json_extract(json,'$.w') w, json_extract(json,'$.mode') mode,
       json_extract(json,'$.reason') reason
  from ledger
 where ts >= '2026-10-16T00:00:00' and ts < '2026-10-16T18:45:00'
   and writer='brain.body.rest_watch' and source='gateway'
 order by ts;
```

**260 rows** *(measured here)*. **This writer qualifies as an instrument** and I
checked that before using it: inter-row gap min **40.0 s**, p50 **300.3 s**, p90
**300.5 s**, max **305.7 s**, and **0 gaps over 310 s** across the whole window
— including across the 11:36:02.609Z restart *(relayed stamp; the row at
11:36:02.669 is measured here)*. It is continuous, not edge-driven, so
"nearest before" is never a stale carry of more than one cadence, and **an
absent row would be unambiguous**. There are none: `resting` nearest-before was
**ABSENT for 0 of 25** arrivals.

**Nearest-before staleness over the 25 arrivals** *(measured here)*: min
**1.7 s**, p50 **130.9 s**, max **298.5 s** — every one inside one 300 s
cadence. No claim below rests on a row 40 minutes old.

**`resting` at the 25 leave-gated arrivals: True at 2, False at 23.**

I re-derived that by a second, independent route before reporting it, because
"resting at every arrival" is exactly the too-tidy shape and the complaint
invites it. The window has only **5** `resting` transitions:

| ts | `resting` | `depth` | `w` | `reason` | `wake_ceiling` |
| --- | --- | --- | --- | --- | --- |
| 00:02:52.260 | False | 0.0 | 0.8143 | cadence | 1.0 |
| 06:14:32.501 | **True** | 1.0 | 0.1498 | resting | 0.8344 |
| 06:30:33.553 | False | 0.0 | 0.7929 | resting | 0.7988 |
| 07:53:18.712 | **True** | 1.0 | 0.1498 | resting | 0.6149 |
| 15:55:16.853 | False | 0.0 | 0.9988 | resting | 1.0 |

*(measured here)*

So `resting=True` held over exactly two intervals, 06:14:32–06:30:33 and
07:53:18–15:55:16. Of the 25 arrival stamps, exactly **two** fall inside them:
**06:30:17.175** and **15:55:10.395**. The interval method and the
nearest-row method agree to the row. 2 of 25, not 25 of 25.

**The two resting arrivals, and the wake latency after each** *(measured here)*:

| arrival | prior rest row | staleness | first `resting=False` row after | **latency** |
| --- | --- | --- | --- | --- |
| 06:30:17.175 | 06:29:33.477 `resting=True depth=1.0 w=0.0828` | 43.7 s | 06:30:33.553 | **16 378 ms** |
| 15:55:10.395 | 15:51:16.624 `resting=True depth=1.0 w=0.0` | 233.8 s | 15:55:16.853 | **6 458 ms** |

Both wakes are **bounded below by the rest writer's own cadence**, so read them
as "no later than", not as the mechanism's response time. Both are also the
greeting path firing, not the event: a `presence` turn was submitted at
06:30:19.571 and 15:55:12.462 (§5), which is the `gates.py` wake the brief
cites.

**The arrival nearest Ryan's complaint.** The 18:10:43.600 `id:` row, the one
sitting at his 18:1xZ message, found the robot **awake**: nearest-before rest
row **18:10:26.392**, `resting=False`, `depth=0.0`, `w=0.881`, staleness
**17.2 s** *(measured here)*. **It is also not an arrival** — it is one of the
62: his previous `person.leave` is at **16:04:38.553** and his next at
**18:21:51.964**, with **no other `id:`-rung leave strictly between them**
*(measured here)*. Whatever he experienced at 18:1xZ, the store says the robot
was not asleep and the roster did not think he had just come in.

**A bound trap worth recording, since the brief's advice inverts here.** The
stored stamp carries a trailing `Z` (`'2026-10-16T18:58:25.531Z'`). Dropping the
`Z` is right for a whole-second window bound — that is the brief's rule and it
is used throughout above — but an **exclusive** bound written against a specific
row's stamp *without* its `Z` is lexically **less** than that row and therefore
**includes** it: `ts > '2026-10-16T16:04:38.553'` returned the 16:04:38.553 row.
My first count of this gap came back as 1 leave for that reason and was 0 once
the bound carried the full stamp.

## 4. `BRAIN_MIND_PRESENCE_WAKES`

Read from the brain **child** process's own environ, that one name alone, by
locating the child with `pgrep -P` and never `pgrep -f`:

```
PARENT=2698588                      # /home/ryan/.local/bin/uv run brain
CHILD=$(pgrep -P $PARENT)           # -> 2698593, exactly one child
tr '\0' '\n' < /proc/$CHILD/environ | grep '^BRAIN_MIND_PRESENCE_WAKES='
```

```
BRAIN_MIND_PRESENCE_WAKES=1
```

*(proc read)* — child pid **2698593**, started **Fri Oct 16 11:36:00 2026**,
which is the 11:36:02.609Z restart *(start time measured here from
`ps -o lstart=`)*. One child, so there is no ambiguity about which process was
read. The environ holds 113 names; **112 of them were not read and are not
reported**. `~/.config/hexapod/brain.env` was **not** read, cat'd, sourced or
echoed, and no default was substituted.

**So ruling 3's premise holds as stated**: the knob is ON, which means the
greeting path *may* submit, and §5 shows it did — 8 times — so nothing below
is the knob being off.

## 5. `presence` turns against the arrival count

```sql
select count(*) from turns
 where ts >= '2026-10-16T00:00:00' and ts < '2026-10-16T18:45:00'
   and role='user' and source='presence';
```

**8** *(measured here)*. **The value was tested, not the row**: a `count(*)`
always returns a row, so `(0,)` would have read as truthy; this is the integer.

**Denominators, named, both of them:**

- against the **leave-gated arrival count (25)**: **8 / 25 = 0.320** presence
  turns per arrival. **This is the figure I stand behind**, because 25 is the
  count of events a presence turn could answer.
- against **the brief's literal filter (87)**: 8 / 87 = 0.092. Reported for
  completeness and **not** to be quoted as a rate: 62 of the 87 were not
  arrivals (§2.1b).

**An independent corroboration, and it matches to the row** *(measured here)*:

```sql
select ts, json_extract(json,'$.spoke') spoke, json_extract(json,'$.admission') admission,
       json_extract(json,'$.why') why
  from ledger
 where ts >= '2026-10-16T00:00:00' and ts < '2026-10-16T18:45:00'
   and writer='brain.mind_loop' and json_extract(json,'$.event')='wake_delivered'
   and json_extract(json,'$.kind') like 'arrival:%' order by ts;
```

**8 rows**, all `spoke=True`, all `admission=run_now`, all `why=submitted`, at
02:03:42.740, 02:51:56.012, 03:33:46.102, 04:06:11.321, 04:57:08.126,
06:30:19.571, 15:55:12.462, 16:15:34.896 — each within ~1.5 s of a `presence`
turn, and the eight turns are at the eight matching stamps. Two separate
writers, the same eight events. The full `wake_delivered` census is 282 rows,
of which 272 carry an **empty-string** `$.kind` and 2 carry an
`unknown:…:dwell` kind with `spoke=False`; I report the 8 as 8 of 282 and do
not let the empty-string bucket stand for a classification.

**The part that bears on the complaint: none of the 8 is after 16:15:34.896.**
The 18Z arrivals — 18:31:25, 18:35:16, 18:36:31, all leave-gated, all with the
robot awake — produced **0** presence turns *(measured here)*. 17 of 25
arrivals got no presence turn at all.

## 6. The gaze latency — what the store can and cannot say

### 6.1 The row family, by census, and the answer is: there isn't one

```sql
select writer, json_extract(json,'$.event') ev, count(*) n from ledger
 where ts >= '2026-10-16T00:00:00' and ts < '2026-10-16T18:45:00'
   and (json_extract(json,'$.event') like '%gaze%' or json_extract(json,'$.event') like '%pose%'
     or json_extract(json,'$.event') like '%look%' or json_extract(json,'$.event') like '%orient%')
 group by 1,2 order by n desc;
```

Three families, and the key names of each were read before any of them was used
*(measured here; key NAMES and value TYPES only — no coordinate value was
printed at any point)*:

| writer | event | n | carries a target? |
| --- | --- | --- | --- |
| `brain.body` | `body.pose` | 29 960 | **No.** Keys are `held_s, moving, pitch_deg, pose_seq, session_id, ts, was_moving, yaw_deg`. A direction, not a who. |
| `brain.body.gaze_policy` | `social.gaze_policy` | 397 | A `who`, on 151 of 397 — but it is a **policy transition**, not a frame. |
| `brain.body.gaze_relay` | `body.gaze_drop` | 4 | `frame_who` and `policy_who` — but it is a **drop diagnostic**, written on a `dropping` edge. |

**So: no row family in this store records a gaze TARGET as executed.** The
brief's "`body.gaze` or the relay's rows" — there is **no `body.gaze` event in
the window**, and the relay writes 4 rows in 18.75 h.

**The latency the brief asks for — arrival row to the first gaze frame toward
him — is therefore UNMEASURABLE from the store.** Not zero, not large:
UNMEASURABLE.

**What would record it**, stated so it can be built rather than argued: a row
emitted by the relay **per gaze command it actually sends**, carrying the
`who` the command was aimed at (or the pid), the policy in force, and the
`pose_seq` it produced — so a target can be joined to the `body.pose` row that
executed it. `body.gaze_drop` already carries exactly the right pair
(`frame_who`, `policy_who`); it is written only on a `dropping` **edge**, so it
is an alarm and not a trace. Either that row at command cadence, or `who` added
to `body.pose`, closes it.

### 6.2 What I can measure, labelled as what it is

**A POLICY-DECISION LATENCY, NOT A LOOK LATENCY**: the arrival row to the first
`social.gaze_policy` row whose `who` is him.

```sql
select ts, json_extract(json,'$.policy') policy, json_extract(json,'$.who') who,
       json_extract(json,'$.from') prev
  from ledger
 where ts >= '2026-10-16T00:00:00' and ts < '2026-10-16T18:45:00'
   and writer='brain.body.gaze_policy'
   and json_extract(json,'$.event')='social.gaze_policy'
 order by ts, id;
```

Two corrections were needed before this number meant anything, and both are
measured controls, not care:

**(i) `who` must be resolved by `$.pid`, not by key equality.** 14 distinct
`who` values appear; 1 is his `id:` key, 13 are `tr:`/`anon:` keys. Mapping
every key to its `$.pid` from the `person.*` rows *(measured here: 3 keys carry
a pid in the window, 0 of them map to more than one pid)* classifies the 397
rows as **128 HIS**, 23 **UNATTRIBUTABLE** (a `who` with no `$.pid` on any
`person.*` row in the window — a `tr:` key before the mint), 247 with no `who`,
and **0 naming a different pid**. **Those 23 are not another person**; calling
them one would have been a false finding, and two arrivals' latencies turn on
them.

**(ii) The row is EDGE-DRIVEN, so "no row" means UNCHANGED, not "not
looking".** `$.from` equals the previous row's `$.policy` on **395 of 396**
consecutive pairs *(measured here)* — the stream is a state machine and the
state must be carried forward. Had I not, four 16Z–18Z arrivals would have been
reported with latencies of **20 to 110 minutes**, which would have read as
damning and would have been the brief's complaint "confirmed" by an instrument
measuring silence. The single carry break is the control working: prev
**07:53:01.361 `policy=explore`**, next **15:55:12.998 `from=follow`**, across
a **28 931.6 s** gap that spans the 11:36:02.609Z restart. The process booted to
its own default and the store has no row for it, so for the 15:55:10 arrival the
**in-force policy is UNMEASURED**, not `explore`. That is the brief's own
warning, and my first instrument broke on it.

### 6.3 The three latencies, and all 24

The brief asks for three. **The three most recent leave-gated arrivals**,
which are the ones in the behaviour Ryan is complaining about:

| # | arrival (`id:` rung) | policy in force | **latency to a `social.gaze_policy` row naming him** | that row's policy |
| --- | --- | --- | --- | --- |
| 23 | 18:31:25.033 | `explore` (row 171.2 s old) | **25 ms** | `glance` |
| 24 | 18:35:16.275 | `explore` (row 2.1 s old) | **1 305 ms** | `follow` |
| 25 | 18:36:31.887 | `follow`, who **UNATTRIBUTABLE** | **13 954 ms** | `follow` |

*(all measured here)*

**Read #23's 25 ms with suspicion, and #25's 13 954 ms with more.** 25 ms is
not the brain reacting to the arrival event — it is the same roster tick
emitting the enter row and the moment pipeline updating the policy, 5 ms apart
for the first row of that burst. And #25's in-force `who` is one of the 23
unattributable keys, so "was it already on him" is **UNMEASURED** for that
arrival and the 13 954 ms is an upper bound on nothing better defined.

For the denominator, all 25 *(measured here)*: **1** arrival found the policy
already on him (latency **undefined**, not zero), **1** had an UNMEASURED
in-force policy across the restart, and the measurable set is **24**:

```
3, 25, 302, 1075, 1154, 1189, 1205, 1232, 1292, 1305, 1306, 1430,
1463, 1489, 1511, 1560, 1954, 2098, 2143, 2221, 2447, 2546, 2603, 13954   (ms)
```

**n=24, min 3 ms, p50 1 463 ms, max 13 954 ms.** 22 of the 24 are under 2.7 s.

### 6.4 This refutes the brief's mechanism for the enrolled resident

The brief predicts *(relayed)* that "a person who walks into an empty room is
first looked at when the NEXT check-in falls due, **30 to 90 s** later", from
`CHECKIN_S = (30.0, 90.0)`. **Measured, the policy named him at a median of
1 463 ms, and not one of the 24 exceeded 14 s.** The brief's citation is not
wrong about the constant — *(source read,
`brain/src/brain/body/gaze_policy.py:177` at `origin/main`)* `CHECKIN_S` is
`(30.0, 90.0)` — it is wrong about which branch the enrolled resident takes.
*(source read, `brain/src/brain/social/moment.py`, `render`, at `origin/main`)*:

```
if openness == rows.OPENNESS_ENGAGED and who is not None:
    return Follow(who=who)
if band(best_f) == rows.FOCUS_BAND_TRAILING and who is not None:
    return Follow(who=who)
...
return Explore(period_s=..., checkin_s=CHECKIN_S, checkin_dwell_s=CHECKIN_DWELL_S)
```

`Explore` — and therefore `CHECKIN_S` — is the **fall-through**. For the one
person in this house whose focus sits in the trailing band, `render` returns
`Follow(who)` as soon as `who` is him, which is the ~1.5 s measured. **The
30–90 s wait is real for a person whose focus has decayed out of the band, and
the store has no such person in this window** (0 rows naming a different pid,
§6.2i). gx10-2 should size ruling 1 knowing that for Ryan the glance it adds
lands on top of an existing ~1.5 s `follow`, and that the arms the brief
specifies (a new `who` under `Explore`) are testing the branch his own arrivals
do **not** take.

Also from `render`, bearing on ruling 2: `if openness == rows.OPENNESS_RESTING
or rest_factor <= 0.0: return None` — "PUSH NOTHING". *(source read)* At
`resting` no policy is pushed at all, which is consistent with the 2 resting
arrivals and with decision 68.

## 7. The measured quantity that IS consistent with the complaint

Three findings, measured, that §6's fast median does not explain away. **None of
these is proposed as the cause**; they are the quantities whoever judges the fix
should hold on to.

1. **A 2 h 04 m silence in the policy stream across 5 "arrivals" and 20
   openness flips.** No `social.gaze_policy` row between **16:17:35.668** and
   **18:21:52.101** *(measured here; the largest gap in the window after the
   restart gap: 7 456.4 s)*. Inside it:

   ```sql
   select ts, json_extract(json,'$.event') ev from ledger
    where ts > '2026-10-16T16:17:35.668' and ts < '2026-10-16T18:21:52.101'
      and json_extract(json,'$.event') in ('person.enter','person.reappear','person.leave')
      and json_extract(json,'$.key') like 'id:%' order by ts;
   ```

   **5** `person.enter` rows (16:41:40.681, 16:41:41.768, 17:31:44.536,
   17:48:15.404, 18:10:43.600) and **exactly one** `person.leave`, at
   **18:21:51.964** — **137 ms before the policy row that ends the silence**
   *(measured here)*. Plus **20** `social.openness` rows alternating
   `available`/`engaged` *(measured here)*.

   Read together that is two things, not one. **The policy does react to a
   leave, in 137 ms** — so the silence is not a dead writer. And **it reacts to
   nothing else**: with `render`, both `available` and `engaged` return
   `Follow(him)` while his focus is in the trailing band, so the 20 flips and
   the 5 enters changed no state and wrote no row. Which means **his real
   walk-ins in that window produced no arrival event and no policy change,
   because the roster never said he had left.** The roster's leave gating
   (`age > PERSON_TTL_S` and `persistence < 0.05`, plus the 12 s hold, inside a
   600 s identity linger) *(source read, `people.py`)* is what holds him
   present. An event-driven design keyed on the arrival row has **5 events
   available** in that window — each with `identity` NULL at emission (§2.1a).
2. **The policy pointing at him is not the head going there, and the store
   proves the two can diverge.** The one informative `body.gaze_drop` row,
   15:55:13.129: `dropping=False`, `for_s=15550.426`, `policy=follow`,
   `polls=57`, **`blind_polls=380657`**, `offered=23`, **`passed=1`**,
   `policy_dropped=22` *(measured here)*. For **4 h 19 m** (11:36:02.718 to
   15:55:13.129) the relay dropped a `follow` policy for want of a frame. The
   proxy agrees: **9** `body.pose` rows in that whole 4 h 19 m, against 9 006
   in the 2 h 04 m silence *(measured here)*. The head did not move for over
   four hours while the policy said `follow`. Nobody saw it — there were no
   arrivals between 07:51:39 and 15:55:10 — but it is the measured proof that
   "policy names him" and "the head looked at him" are different claims, and
   §6's latency is only the first.
3. **17 of 25 arrivals produced no presence turn, and none after 16:15:34**
   (§5). Ruling 2's "the wake is a side effect of a greeting that may not come"
   is **supported** as a count: the greeting came for 8 of 25.

## 8. Six instruments of mine that would have published a wrong number

Each is listed with the control that caught it, because the pattern is the point
and all four are one shape: **a reading that confirmed the complaint.**

1. **A latency over an edge-driven state, read as silence.** My first pass took
   "first `social.gaze_policy` row naming him after the arrival" without
   carrying the state, and reported **1 241 458 ms** for the 18:10:43 row,
   3 580 522 ms for 17:31, 6 584 377 ms for 16:41, 29 763 620 ms for 07:39. All
   four are the policy **already** on him with no reason to write a row. Caught
   by carrying `$.from` forward and finding 395 of 396 pairs consistent (§6.2ii).
   This is the same family as "a rate over an edge-driven writer measures churn,
   not presence", and it is the one that would have done real damage: four
   figures reading as 20 to 110 minutes, in the hours Ryan is complaining about.
2. **A carry-forward across a restart.** Having fixed (1), my instrument then
   reported the 15:55:10 arrival's in-force policy as `explore` — carried from
   **07:53:01**, 8 hours and one restart earlier. Caught by the `$.from`
   mismatch control, which flagged exactly one break and it was that one. Now
   **UNMEASURED** (§6.2ii).
3. **"Toward him" by key equality.** Resolving `who` by string-matching the
   `id:` key classified two arrivals' in-force policy as `follow(someone else)`
   and the 23 lower-rung rows as a different person. By `$.pid`: **0** rows name
   a different pid and the 23 are **UNATTRIBUTABLE** (§6.2i). I would have
   invented a second person in the house.
4. **A 50.0% that measures nothing.** `body.pose` shows `moving=True` on exactly
   **4 503 of 9 006** rows in the silence window, and **332 of 664** after it.
   Exactly half, twice — the too-tidy shape. It is not a duty cycle: the writer
   is edge-driven on `moving`, so rows alternate False/True by construction and
   **50% is the writer's shape, not the robot's**. Reported here only so nobody
   quotes it as "the head moved half the time". The informative figure from the
   same column is the **count** (9 rows in 4 h 19 m vs 9 006 in 2 h 04 m), not
   the ratio.

Two smaller ones:

5. **A census whose largest bucket is empty.** The `wake_delivered` census's
   largest bucket is an **empty-string** `$.kind` (272 of 282). That has
   classified nothing, so the 8 `arrival:*` rows are reported as 8 of 282 with
   the bucket named, not as "the wake kinds" (§5).
6. **An exclusive bound written without the stamp's `Z`, which includes the row
   it was meant to exclude** — my first read of the 16:04–18:21 leave gap
   returned 1 leave and the 1 was the boundary row itself. Recorded at the end
   of §3 because it is the brief's own `Z` rule applied one level too far, and
   it fails in the direction of a FALSE row rather than a missing one.

One more that is not a fault but is the shape I was told to watch for: **a
figure too tidy, re-derived and it survived.** `resting=True at 2 of 25` was
checked twice by independent routes (nearest-row and transition-interval) before
being reported, precisely because it is the clean refutation of a claim the
complaint invites (§3). Both routes agree to the row.

## 9. What this hands gx10-2, and what it does not

- **The arrival count to judge the fix against is 25**, not 87 and not 98. The
  87-row filter the brief specifies includes **71 write-time redirects** and
  **62 rows fired while he was already present**. If a fix is scored on 87, it
  will be scored on 62 non-events.
- **The arrival source question ruling 1 leaves to the worker has a measured
  constraint**: every `id:`-rung `person.enter` in this window carried
  `identity` **NULL** and `retired_from` on the `anon:` rung. A source keyed on
  "`person.enter` with an identity" sees **0 of 71**. `person.reappear` is the
  only arrival-family row in the window that arrives with `$.identity` set
  (16 of 16).
- **The glance ruling 1 adds is not what is missing for Ryan.** His arrivals
  already reach `follow(him)` at a p50 of 1 463 ms over n=24 (§6.3), by
  `render`'s trailing-band branch and not by `CHECKIN_S` (§6.4). The brief's
  `Explore`-plus-new-`who` arms test a branch his arrivals do not take.
- **The wake ruling 2 adds is supported by a count**: 8 presence turns for 25
  arrivals, none after 16:15:34, and the `identity`-NULL guard means the
  existing `_maybe_arrival_wake` was unreachable on all 71 enters.
- **The term step 1 could not measure** is whether the head went anywhere. No
  store row records a gaze target as executed (§6.1). Until a relay row carries
  the `who` it aimed a command at, **ruling 1's "glances toward the new face
  within about one second" is not falsifiable from the store** — only the policy
  decision is. §6.1 names the row that would close it. If gx10-2 wants step 5's
  publish read to mean anything, that row is worth landing with the fix.

## 10. Accounting

No test, no `make`, no pytest, no sudo, no `systemctl`, no docker verb, no
`journalctl`. No git write. `/home/ryan/Repos/Hexapod` was read via
`git show origin/main:<path>` and never written. The only mutation anywhere is
this file in `/dev/shm/hx210`. 112 of the brain child's 113 environ names were
not read. No receipt is claimed and nothing was restarted or published.

---

# Sections 11 onward: the build (gx10-2)

Box: gx10-2. Author: gx10-2, 2026-10-16. Steps 2 and 3a of the amended brief
(ruling 1, and the rulings that followed two stops). **Serves
`docs/architecture/personality.md` sections 3.1 and 3.3**, and this push moves
no row of its own: the 3.1 row moves at 210's publish, which has not happened.
*(This push DOES move 4.1 and 3.6 — they are 206's and 208's, stale since
gx10-1's 21:29:34.474Z restart, and the worker moves rows.)*

**PROVENANCE.** *(measured here)* = run by me on gx10-2 with the command
beside it. *(source read)* = read by me in the tree at the commit named.
*(gx10-1)* = its box, its measurement, not re-measured here — gx10-2 has no
`hexapod.db` and must never have one, so every store figure below is section
1's or a message's.

## 11. What was built, in one paragraph each

**Perception.** `_maybe_enter`'s enter branch loses `if entity.identity:`.
`_maybe_arrival_wake`'s subject is `identity or was_known_as or key`, in that
order, and refuses the bottom rung of `entity_key`'s ladder: an unnamed
subject must be at least `anon:<pid>`. A new `key_last_seen` map gives the
unnamed subject its own pre-tick value so the 300 s clause cannot pass
vacuously. `_rekeyed` loses its guard too, because `tr: -> anon:` is the
instant a stranger becomes somebody to wake for.

**The ledger.** `Person.arrival_wake_fired` / `arrival_wake_fired_at`, a
SECOND latch beside the dwell speaker's, merge-sticky at both in-memory merge
sites and across `persons_store`'s, persisted on the same row, cleared by
rules 5's existing `> 3600 s` clause. Applied at `PersonsStage`'s drain — the
one object holding both the model and the ledger — and only to SILENT
arrivals. `PersonsStage.arrival_wakes_latched` counts the refusals.

**The brain.** The presence job calls `rest.wake` on ANY arrival wake row,
named or not, ABOVE the `enabled` check, the hold check and `speaks`:
`BRAIN_MIND_PRESENCE_WAKES` governs whether the robot SPEAKS about an arrival
and does not decide whether it may open its eyes. `GateStack.wake_now`
factors the turn gate's three lines so both callers run them in one order;
`app.py` pushes the frame itself, without which the body waits up to
`WATCH_PERIOD_S` (20 s) for the rest watcher. `presence.arrival_key` makes the
unnamed kind a deliberate NON-SPEAKING kind, logged as wake-only rather than
as an unknown kind.

## 12. Removing the identity guard alone would have changed nothing

The chain that ends sleep is: perception wake row -> `presence.vocabulary`
returns TEXT -> `Wake.speaks` -> a `trigger="presence"` TURN -> `gates.py`'s
early rest wake. **`rest.wake` is reachable only from a turn.** No text, no
turn, no wake.

And `vocabulary` refuses every unnamed arrival spelling by construction
*(measured here, driven against the live tree rather than read)*:

    'arrival:Ryan'          -> speaks
    'arrival:None'          -> REFUSED
    'arrival:anon:450ed9'   -> REFUSED
    'arrival:tr:7'          -> REFUSED
    'unknown:450ed9:dwell'  -> speaks

The `name.lower() == "none"` clause sitting in that function exists because
somebody has already seen `arrival:None` once. So the perception half alone
would have landed green and left the robot exactly as asleep as before, which
is why 210 is two halves and not one.

## 13. Three wrong turns, each caught by a different instrument

Recorded because the sequence is the finding: **every one was caught by a
check, and no two by the same kind of check.**

### 13.1 The reappear branch — caught by a docstring written at task 36

gx10-1's census said `person.reappear` carries an identity on 16 of 16 rows
and sits in the branch that never called the wake. I read that as an
oversight and put the call below the if/else so both branches reached it.

It is not an oversight. `test_a_return_inside_the_enter_refractory_is_a_
reappear_not_a_greeting`'s docstring says so outright: *"301 s away — past
`REGREET_AFTER_SECONDS` 300, inside `PERSON_ENTER_REFRACTORY_S` 600 —
produces `person.reappear` and NO greeting ... **this is a second gate in
front of it**."* **A census counts rows; this is a rule about which branch a
row is in.**

**THE WINDOW IS WHY NOTHING ELSE CAUGHT IT.** The fault fires only between
300 and 600 s: inside 300 the re-greet clause refuses anyway, past 600 it is
an enter and should wake. Every fixture outside that band passes either way —
**including my own reappear arm, which I had set at 400 s deliberately
because both bounds held, and which asserted that a wake appears there.** I
wrote the defect down as an expectation and then cited it to gx10-1 as
evidence the branch was fixed.

### 13.2 The bare track — caught by gx10-1's replay gate

The first cut keyed the unnamed wake on `entity.key`, which includes
`entity_key`'s bottom rung. The replays, 2 of 2 sequences *(gx10-1)*:
`arrival:tr:df0a8a` at **1.126 s** against a person whose pid (`7c32c7`) did
not exist until the dwell wake nineteen seconds later.

**The claim it rested on was mine and was false**: *"floored by the mint rule,
so it is one wake per newly minted anonymous person, not one per flicker"*.
The mint floor guards the PID; `tr:` is the rung below it. A track lost and
re-acquired takes a fresh key, so that shape was one wake per TRACK — the
churn the `was_known_as` arm exists to prevent, arriving through the other
arm.

**The harness could not have caught it.** Its easiest fixture is a face with
no gallery match, and the first cut asserted that wakes. The replays
disagreed with the unit tests because the replays carry the ladder and the
model-free harness does not.

After the fix *(gx10-1's re-run)*: `arrival:anon:51f72f` at 3.001 s and
`arrival:anon:caa5de` at 3.001 s, **the arrival's pid identical to the dwell's
in both sequences**, so it is provably the minted person and not a track.

### 13.3 The shared latch — caught by a test for a different thing

With one latch for both arrival kinds, the silent wake minted at the mint
consumed the greeting due two seconds later:
`test_a_real_departure_still_greets_exactly_once_on_his_return` read
`['arrival:anon:06ed28']` where it wants `['arrival:Ryan']`, **same pid**.
Ryan woken for and never greeted on his return — the feature inverting
against the one person it exists for, and it would have read as correct in
every count-based assertion.

A named `arrival:<name>` is a SPEECH act and keeps the gates it always had
(the 300 s re-greet clause, the 600 s refractory); only the silent kind takes
the latch.

### 13.4 And the helper asserted the opposite of the ruling

`one_arrival_per_pid` counted a silent wake and a named greeting for one pid
as a violation. **That pair IS the designed shape** — eyes open at the mint,
greeting when the gallery names him — and the fixture that caught it is the
one it was written for: `arrival:anon:5e3025` at 1730.875 and `arrival:Ryan`
at 1732.0, one visit, both correct.

**Three of my own checks were wrong in the direction of their own hypothesis
tonight, and all three were caught by running them rather than by reading
them.** That is the useful form of the lesson: reading confirms a clause
exists, never that it fires, and never that it fires for its own reason.

## 14. "One wake per person" is now one SPEECH ACT per person per visit

The latch made five more tests red, in files 210 does not touch, and they
shared one property: `len(wakes) == 1`. That WAS the spelling of "one speech
act per visit" while every wake spoke, and it stopped being that spelling the
moment a silent wake existed.

Ruled by the planning session, 2026-10-16: **the property is one speech act;
"one wake of any kind per visit" is withdrawn explicitly.** The five count
speaking wakes now and each PINS the arrival wake where its fixture makes one
— a test that merely stopped counting it would stop noticing it.

**The discrimination is imported, never respelled.** `tests/rules/
wake_kinds.py` wraps `brain.mind_loop.presence.arrival_key`, `arrival_subject`
and `vocabulary`; no file spells `startswith("unknown:")` for itself. Five
files each growing their own is how `brain/row_keys.py` came to exist.

Rules 5 carries the dated row: the second latch, its merge and persistence
behaviour, the withdrawn spelling, and the five files that held it.

## 15. The limit, with its mechanism and its measured ceiling

**A per-pid latch cannot see a returning person at arrival time.** A re-mint
is a new pid; the only thing that re-unifies pids is Consolidate — every 60 s
(`CONSOLIDATE_EVERY_S`), needing `>= 3` prototype pairs at cos `>= 0.6`,
prototypes that accrue only after the 20 s dwell. The arrival wake fires at
~3 s. **That is why the dwell wake has never had this problem and the arrival
wake does: the dwell fires after the ledger has something to work with.**

So a stranger who re-mints inside the hour can draw a second SILENT wake. Its
cost is a wake and never speech.

**The ceiling is measured** *(gx10-1, fifteen days)*: 26.0 % of arrivals are
within 300 s of a leave (576 of 2,219), and of the 787 such arrivals carrying
a pid, **12 carry a pid never seen before — 1.5 %**, about one a day. Both of
gx10-1's caveats hold: the "within 300 s" bound uses the nearest preceding
leave of ANY subject, so the denominator is generous and 1.5 % is a ceiling
rather than a point estimate; and 230 arrivals carry no pid at all and are
excluded BY NAME, because an absent pid is absent and not a reused one.

Ruled a limit to record and not a third mechanism to build.

## 16. The receipt, and a figure that is not box-independent

```
gates210d  FULL  HEAD fdc30681  TREE 828b8c7bb27d201e8684ad6414b3027d0bdfca78
RECEIPT end 2026-10-16T22:54:50Z
sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
  lint          21:51:08Z -> 21:51:13Z
  test          21:51:13Z -> 22:00:15Z   9033 passed, 14 skipped, 13 deselected, 1 xfailed
  test-overlay  22:00:16Z -> 22:00:43Z   34 passed
  test-orders   22:00:43Z -> 22:27:43Z   three passes, 9033 each
  test-clock    22:27:43Z -> 22:54:50Z   the five known artefacts and nothing else
MIDGATE PASS test: own-cgroup=2 on attempt 2 of 20, both pids named
dirty-lines 1 before / 11 after -- every one an untracked receipt artefact
nvrm-in-window 0, against a non-zero since-boot control by the same --since form
```

**Four consecutive 9033s** — the test gate and all three order passes — which
is the reconciliation holding across shuffles rather than once.

**AND THE SUITE TOTAL IS NOT BOX-INDEPENDENT.** 9033 passed **on a box
resolving 4 of 5 declared tokenizers**; gx10-1 resolves 2 of 5, and that is
the whole of the one-test difference between our runs
(`test_align_head_candidate.py`'s glob-parametrized cases). CLAUDE.md already
carries that test as the glob-parametrize entry — the 8,167-against-8,164
chase across both sessions, nine dead hypotheses — and tonight was its second
payment: two exchanges spent on a +1 that was a checkout artefact. **The half
that was missing is the reader's: a suite total quoted across boxes carries
the resolved-tokenizer count, or it is not comparable.** gx10-1's catch. It is
the live-set series' lesson in a second instrument, and in both cases the
figure that travels is the one nobody thought to qualify.

### 16.1 And my reconciliation of it was wrong first

I compared gx10-1's `passed + failed` against my `collected`, left its skips
and xfailed out, and reported an unexplained +2 — one message after invoking
the 183 lesson to insist on per-file reconciliation. Its composition closes
with nothing open: 9024 + 7 + 15 + 1 = 9047 = my collected. **A net taken
across two differently-composed totals is the fault the rule is about, and
quoting the rule is not obeying it.**

## 17. The confirming pass on gx10-1

*(gx10-1, tree `828b8c7b`, checkout rc checked before anything ran)*

    three changed files   56 passed, 1.39 s
    full suite            9032 passed, 15 skipped, 13 deselected, 1 xfailed
                          anchored ^FAILED / ^ERROR: 0
    replay gate           2 passed, 1 skipped, 9058 deselected

The replay gate is the one that matters: it is the arm that caught 13.2, and
it passes against the four clauses **each driven to failure before being
trusted** (§18).

## 18. The replay gate pins the property, not the count

`tests/replay/test_perception_gate.py` required every wake to be
`unknown:<pid>:dwell` with `dwell_s >= 20`. That assertion could not have
told 210's defect from 210's feature: it rejects `arrival:tr:df0a8a` and
`arrival:anon:7c32c7` for the same reason. Replaced with four clauses: no
subject on the `tr:` rung; an unnamed arrival names a pid the recording
actually minted; the dwell wake unchanged; and **at most one wake per visit
returning non-None from `vocabulary`**.

Every clause was driven to failure against gx10-1's verbatim wake records
before it was trusted *(measured here)*: the two real sequences pass, and the
pre-fix bare track, an invented pid, a short dwell and a two-speaker visit are
each rejected by their own clause with their own message.

**AND DRIVING IT CAUGHT A DEFECT IN THE GATE ITSELF.** Clause 2's first draft
asked a pid of EVERY arrival; a named arrival carries none in its kind, so it
compared `""` against the minted set and rejected a correct wake — and it
rejected the two-speaker input for THAT reason instead of clause 4's, which
meant **clause 4 had never been exercised at all**. A gate whose clauses can
shadow each other reports a pass for the wrong clause and a fail for the wrong
one too, and only the must-fail inputs can show it. Narrowed to the unnamed
arm, with the named-arrival-alone case kept as a passing control.

**Two things deliberately NOT asserted**, both recorded in the file:

* `wake["at"]`. The arrival fires at **3.000671 s and 3.000889 s** across two
  different recordings — round, 0.9 ms apart, so a threshold and not a
  coincidence. It is **not** `MINT_FRAMES` (8 at the replays' 8 Hz is 1.0 s),
  not `KNOWN_MIN_AGE_S` (2.0), and the only 3.0 s nearby is the hold task 35
  Part B.1 REMOVED from `_maybe_enter`. **An open term**: an assertion on it
  would be an assertion on a constant nobody has identified.
* `wake["delivered"]`, false on every wake because the replay harness has no
  brain. Any delivery assertion passes vacuously here — gx10-1's catch.

## 19. What 210 does NOT do

* **It does not make the robot look faster at a person it already knows.**
  gx10-1's step 1 measured the policy naming him at a median 1,463 ms over 24
  arrivals, so for Ryan the DECISION was never slow. 210 is about the robot
  being ASLEEP and about a STRANGER.
* **It does not measure the look.** No row records an executed gaze target;
  that is step 3 (ruling 2) and is not in this push.
* **It does not add the arrival glance** (ruling 3, step 5).
* **It adds no knob.** `BRAIN_MIND_PRESENCE_WAKES` keeps its meaning for
  speech alone.

## 20. Owed

1. **210's own gated restart**, gx10-1's. The step line wants
   `PersonsStage.arrival_wakes_latched` beside the usual reads, because **a
   latch that is working and a room with no strangers in it print the same
   absence**. It also wants the first arrival after the restart read for
   whether `rest.resting` went False on the EVENT rather than on a greeting.
2. **Step 4**, gx10-1's: his next three arrivals read for arrival-to-first-look
   latency beside the decision latency — the measurement that says whether the
   slowness he reported is the body's execution rather than the brain's choice.
3. **The 3.1 audit row**, at that publish. Not moved by this push.
4. **Steps 3 and 5** (the pose row's `who`, then the glance), mine, in that
   order.
5. **The 3.0 s constant** (§18), unidentified.

## 21. The publish: the restart carried 210, and one step line could not be read

**Box:** gx10-1. **Author:** gx10-1's orchestrator. **PROVENANCE:** every figure
below is MEASURED HERE at the stamps given, from `/health` and from the tree.
The *fault* in 21.3 is gx10-2's to state and is stated in their section; this
section carries only the measurement that found it.

### 21.1 The gated restart

    live tree       904a5257 -> 2323012d   (fast-forward, clean before and after)
    passengers      named from the span's own diff `904a5257..2323012d`, never from a message:
                      brain/src/brain/app.py
                      brain/src/brain/mind_loop/loop.py
                      brain/src/brain/mind_loop/presence.py
                      brain/src/brain/turn/gates.py
                      perception/src/perception/people.py
                      perception/src/perception/persons.py
                      perception/src/perception/persons_store.py
    NOT a passenger 211 -- no `recall.py` in the span, so it rides a later restart
    imports         all seven modules imported against the LIVE tree BEFORE restarting
    .pth sha256     body ecf7a632328ca39b  brain 74a52cf07e20ad19
                    mind 30109e33ee9b1501  perception 52d413a589a5e3b7   (unchanged)
    started         perception 2026-10-16T23:14:48Z, brain 23:14:51Z, NRestarts=0 both
    after           brain /health 200, Tier A /v1/models 200

The passenger list is taken from `git diff --name-only` over the span rather than
from the handoff's prose, because a restart's cargo is a property of the tree and
not of anyone's account of it.

### 21.2 The before/after, both sides captured

    BEFORE (23:12:54Z)  self_exempt=1 {'gateway:turn': 1}  holds/releases 19/19
                        declined={'asleep': 0, 'speaking': 63}  episodes=5  open=None
    AFTER  (23:15:0xZ)  self_exempt=0 {}                   holds/releases 0/0
                        declined={'asleep': 0, 'speaking': 0}  episodes=0  open=None

Both blocks are per-process and the AFTER zeros are the reset, not a regression.
**63 speaking declines and 5 episodes** in the retired process is 206's counter
doing real work -- up from 3 and 2 at 22:10:04Z -- and `asleep` stayed at **0**
throughout, so **the first asleep decline is still unexposed.**

The `self_exempt=1` in that BEFORE row is 208's exemption having fired, and it
was captured only because `/health` was read before the tree was pulled. What
that near-miss means is recorded in results 208 section 14.2 rather than here.

### 21.3 `arrival_wakes_latched` is ABSENT on `/health`, both sides

The step line this publish was given asks for `PersonsStage.arrival_wakes_latched`
beside the usual reads. **It is not on the surface.** Measured two ways:

1. **Empirically.** A whole-document key walk of `/health` before and after the
   restart finds no path whose name contains `latch` or `arrival_wake`. ABSENT on
   both sides -- so this is not "the counter read 0", which is what a reader
   expecting it would otherwise have written down.
2. **By census of the tree.** `git grep -n 'arrival_wakes_latched'` over `*.py`
   and `*.md` returns **four** references and no fifth:

       perception/src/perception/people.py:1665    self.arrival_wakes_latched = 0
       perception/src/perception/people.py:1975    self.arrival_wakes_latched += 1
       docs/results/210-...md:703                  prose
       docs/results/210-...md:957                  prose (the step line itself)

   No `snapshot()`, `health()` or `describe()` carries it; no ledger row is
   written for it; `git grep -c` over `tests/` returns **0**. It is an in-memory
   attribute of a `PersonsStage` in the **perception** process, while `/health` is
   served by the **brain**.

So the step line could not be carried out from any surface available to either
box, and the gap is structural rather than a timing artefact of this restart.

### 21.4 What DID arrive, and its denominator was already there

`mind.counters.presence_rest_woke` is one of **29** `/health` paths this restart
added, and `loop.py:349-352`'s own comment names it the counter "that answers
*did the fix take*". At 23:19:35Z, 4 m 44 s after the brain came up:

    mind.counters.presence_rest_woke = 0
    mind.counters.presence_woke      = 0
    mind.counters.presence_seen      = 0

**That 0 is ABSENT and not a reading, and `presence_seen` is what proves it.**
A wake counter at 0 beside a *sighting* counter at 0 is a house with nobody in
it; the same wake counter at 0 beside a non-zero `presence_seen` would be the
fix failing. The brain half of 210 therefore already ships the pair that makes
its own zero legible -- the numerator and its denominator on one surface -- which
is the shape the perception half needed and did not have.

No arrival has occurred since 23:14:51Z, so **210's behavioural step lines are
not yet exposed** and nothing about the latch's correctness is claimed here.

## 22. The first exposure: he walked in, and the rows say it was not the sleeping case

Ryan, 2026-10-17 00:51Z, verbatim through the planning session: *"When I just
walked in, it acted as I expected now. Previously when I reported the bug, it
took about 10-15 seconds of me sitting in place before it reacted to me."*

That closes decision 88 on his words, and his sentence does the one thing no
instrument of ours can: it compares against the 10-15 seconds **he** reported
the bug for, a baseline we never measured and now never need to. Everything
below is the row-level read of that arrival. **n = 1. It is a report, not a
verification**, and section 22.2 is the reason the distinction is load-bearing
rather than a formality.

### 22.1 The arrival is 00:36:44.435Z, not "shortly before 00:51Z"

A first window of 00:40-00:56 found arrival wake rows only at 00:53:50/51Z,
*after* he wrote, so the window was widened to the restart. The walk-in is
**2026-10-17T00:36:44.435Z**, 14.3 minutes before his message. Four facts pin
it, all measured here:

* It is the **only** arrival wake between the 23:14:51Z restart and the
  snapshot. Five `wake` rows exist in 23:10Z-00:56Z; the arrival-kind ones are
  the 00:36:44 pair and the 00:53:50/51 pair, and the 00:53 pair is **after**
  the snapshot's `presence_wakes.last_id` 1964765 at 00:53:29.578Z, so
  `presence_rest_woke = 1` belongs to 00:36:44 alone.
* `person.leave` id=1948970 at 23:12:04.519Z (`present_s` 278.526) is the only
  leave in the window -- he was out about 84.7 minutes.
* The named wake carries `away_s` **5122.03** s (85.4 min), consistent with
  that leave.
* His first voice turn after it is 00:37:07.724Z.

**Flagged:** the 14-minute gap makes this an inference from the rows, not a
stamp match to his words. Bounds used, trailing `Z` dropped on both because
they are whole-second window bounds: `ts >= '2026-10-16T23:10:00' AND ts <
'2026-10-17T00:56:00'`, and the narrower `>= '2026-10-17T00:40:00'`.

The three rows of the arrival itself:

| row | id | `ledger.ts` | `$.event` | key | identity |
|---|---|---|---|---|---|
| enter | 1960957 | 00:36:44.435Z | `person.enter` | `id:Ryan`, `retired_from: anon:450ed9` | **null** |
| wake A | 1960958 | 00:36:44.442Z | `wake` | `anon:450ed9` | null, `named:false`, `away_s` null, kind `arrival:anon:450ed9` |
| wake B | 1960963 | 00:36:44.492Z | `wake` | `id:Ryan` | **"Ryan"**, `named:true`, `away_s` 5122.03, kind `arrival:Ryan` |

The enter row's `identity` is **null** and its key was redirected
(`row_keys.py:565-580`), so the event was emitted on the `anon:` rung with no
identity -- precisely the case this task's removal of `if entity.identity:`
unblocked. Wake A is that un-guarded call; wake B is minted 50 ms later once
the identity landed.

### 22.2 The robot was NOT resting, so this exposure did not test the defect's case

Read from a row, not inferred from the absence of activity. Nearest preceding
`brain.body.rest_watch` row, id=1960942 at **00:36:36.665Z**, 7.77 s before the
enter:

    resting  false
    depth    0.89
    w        0.1729
    reason   "depth"
    mode     enforce

`REST_REST_AT` is **0.15** (`brain/src/brain/turn/gates.py:176`), so `w` sat
**0.0229 above** the threshold, roughly 500 s from crossing. `gates.asleep`
reads **False** in the live snapshot. The bracketing rows are -7.77 s and
+293 s (the next is 00:41:37.025Z, `w` 0.9979, `reason` "cadence"), so the
instant itself is interpolated across a 300 s gap; `state.rest` keeps no
history and its live value belongs to a later wake, so it was not used.

**So the robot was dozing at depth 0.89, not asleep.** The arrival wake still
did real work -- `RestScalar.wake()` mints its frame event whenever `resting or
depth > 0.0`, and the rest watcher would otherwise have been up to
`WATCH_PERIOD_S` 20 s behind -- but **the sleeping case this task was written
for has not occurred since the publish**, and nothing here is evidence about
it.

### 22.3 Both wake paths fired in the same tick

* **The arrival path (this task's):** `presence_rest_woke` = **1**, incremented
  at `mind_loop/loop.py:989` only after `arrival_wake("presence")` returns.
  It is the **only** instrument that exists for this path:
  `arrival_wakes_latched` is still ABSENT from `/health` with no publisher, as
  section 21.3 recorded, so its absence is read as ABSENT and not as zero.
* **The ordinary speaking presence path:** `presence_woke` = **1**, run
  `r88be5745ebf1`, `turn_admitted` id=1960970 at 00:36:44.569Z, trigger
  `presence`, `n_present` 1.
* Both `wake_delivered` rows (ids 1960966, 1960969) carry the identical
  mind-loop stamp **00:36:44.541Z**: one `arrival_wake()` call for both rows,
  which is `loop.py:982-991`'s design and is consistent with
  `presence_rest_woke` = 1. Wake A was consumed non-speaking; wake B spoke.

**This exposure therefore cannot isolate the new path.** The pre-fix speaking
path fired in the same tick and would, on this arrival, have produced the same
turn at the same millisecond.

### 22.4 The first-look latency is NOT MEASURABLE as specified

**Because no ledger row records a `look_at` ask.** `asks`/`sent`/`unresolved`
are in-memory only (`brain/src/brain/body/look.py:365,382,415`) and reach only
`/health`; censuses over the window for `json LIKE '%look_at%'` and
`'%LOOK:%'` returned **0 rows** each. The snapshot's `body.look_at.asks` 17 is
the `[LOOK:<ref>]` speech-clause tap, a different mechanism, and
`gaze_relay.py:150` says a per-frame row is deliberately not written.

What could be joined to `id:Ryan`, the same spelling the arrival rows carry:

| the robot's look | row | stamp | from the enter |
|---|---|---|---|
| gaze policy `explore` -> **`follow`**, `who: "id:Ryan"` | id=1960978 `social.gaze_policy` | 00:36:45.526Z | **+1092 ms** |
| a face frame for him actually passed: `dropping:false`, `policy_who`/`frame_who` both `id:Ryan`, `offered:5`, `passed:1` | id=1960979 `body.gaze_drop` | 00:36:45.556Z | **+1122 ms** |

Its predecessor id=1960960 at 00:36:44.448Z reads `dropping:true`,
`for_s:4912.07`, `policy:"explore"`, `blind_polls:119981` -- the relay had had
nothing to pass for 81.9 minutes. A `body.gaze_drop` row's span is
`[previous change, this one]`, so the first passed face frame lies inside
**[00:36:44.448Z, 00:36:45.556Z]**: the head reached him **within 1122 ms** and
the rows cannot narrow it further.

**An alternative reading that matters, and it is not excluded:** the robot-side
focus raise is id=1960977 at 00:36:45.526Z with `raised_by:"addressed"`, in the
same millisecond as the policy flip, so on this arrival **the head going onto
him is downstream of the TURN, not of the rest wake** -- attributable to the
pre-fix path.

**A trap that nearly became a 53 ms first look:** `social.focus` id=1960962 at
00:36:44.487Z carries `who:"id:Ryan"`, `raised_by:"look"`. That is
`FOCUS_RAISED_LOOK` (`social/rows.py:437`), raised on **his** attentive
episode -- him looking at the robot, not the robot looking at him.

The reference stamps for the same arrival: wake consumed 00:36:44.541Z
(+107 ms), presence turn admitted 00:36:44.569Z (+135 ms), ambient thinking sfx
+1141 ms, ack sfx +1763 ms, **first TTS audio 00:36:46.988Z (+2554 ms)** (from
`turn_marks` id=1960996, `anchor_ts` 00:36:46.210Z plus
`attach_to_first_audio_ms` 778.574; `speech_outcome` spoken, `spoken_ms` 2660).
That +2554 ms is the figure closest to his "it reacted to me", against the
10-15 s he reported.

### 22.5 The denominator

    mind.counters.presence_rest_woke    1
    mind.counters.presence_seen        22
    mind.counters.presence_scanned   6759
    mind.counters.presence_woke         1
    mind.counters.presence_stale        0

Captured here at **2026-10-17T00:53:31.338Z**, kept at
`~/bench-archive/211/health-at-20261017T005331Z.json`, before anything could
reset it -- which is the whole reason the figure exists, since a restart zeroes
it.

**`presence_seen` counts consumed rows of every event type, not arrivals, so
1-of-22 is not an arrival hit rate and is not published as one.** The
arrival-specific denominators are **1 of 1 arrival ticks since the restart**,
and **2 arrival `wake` rows -> 1 `arrival_wake()` call** by design.

### 22.6 A defect found in passing: `wake_delivered.why` cannot name this task's own case

`wake_delivered.why` reads **"unknown wake kind"** for the deliberate unnamed
arrival -- both at 00:36:44 and for the 00:53 pair. `arrival_key` is consulted
only for the log line (`presence.py:680`); the row's `why` comes from
`loop.py:1035` and never sees it. So a `wake_delivered` census cannot tell this
task's designed non-speaking arrival from a genuine unknown kind, which is what
`arrival_key`'s own docstring says it exists to prevent -- achieved in the log
and not in the row. Recorded here, owned by gx10-2.

### 22.7 Correcting section 21.4's closing sentence

Section 21.4 ends "No arrival has occurred since 23:14:51Z, so 210's
behavioural step lines are not yet exposed". That was true when written and is
superseded by this section: the first arrival is 00:36:44.435Z. The sentence it
replaces is left in place, because a results file's superseded sentence with a
dated correction beside it is the record and a silently edited one is not.

**No row of `personality.md` moved by this section** -- it is a read of a
landing already recorded, under the same rows section 1 names, and the audit
stands as that push left it.

### 22.8 Ryan's ruling on the two populations, and what it does to 22.2

Ryan, 2026-10-17 01:3xZ, verbatim through the planning session: *"if the
difference is sleeping versus awake then I'm okay with the slower response"*
(RYAN-DECISIONS 88).

That changes how this section should be read, and it is worth saying plainly
because 22.2 was written an hour earlier under the other assumption. **An asleep
arrival's slower wake and look is accepted and is reported as a figure, never as
a fault. An awake arrival is judged against decision 87's bar, a glance within
about a second.** So the two populations are read SEPARATELY, split by the
`brain.body.rest_watch` bracket exactly as 22.2 does for this arrival.

The consequence for 22.2 is a reframing and not a retraction. Every measurement
there stands: `resting` false, depth 0.89, `w` 0.1729 against `REST_REST_AT`
0.15, `gates.asleep` False. What changes is that being awake is **not a gap in
the exposure** -- it is the population his report is about. The planning session
reads the arrival he originally reported the bug for as most likely awake, so
**this arrival's figures are the ones that answer his report**, not a near miss
of the case we wanted (that reading of the original arrival is relayed from
decision 88 and is not re-derived here).

What stays true in 22.2's own words is narrower and still worth keeping: the
*sleeping* case has not occurred since the publish, so nothing here is evidence
about it, and it remains visible as untested rather than as a shortfall. Under
his ruling that is a figure still owed, not a defect still open.

Step 4 therefore reads his next arrivals as two populations by the same bracket,
with the awake set measured against the one-second bar and the asleep set
reported as its own figure.

---

# Steps 3 and 5 (gx10-2, 2026-10-17)

Sections 23 onward. Section 22 above is gx10-1's first-exposure read;
these were first appended under 22 to a file of the BRIEF's name rather
than this one, which `tools/record_check.py` caught on the push gate
("never mentions personality.md") -- a second results file for one task,
the fault CLAUDE.md records against task 148. One record, renumbered.

Box: gx10-2. Author: gx10-2, 2026-10-17. Steps 3 (ruling 2) and 5 (ruling 3) of
the amended brief, built together and receipted once. Audit row moved: **3.1**.

## 23. Step 3: the look becomes measurable

§6.1 of this file censused every gaze-shaped row in the store and found that
**no row family records a gaze TARGET as executed**. The arrival-to-first-look
latency Ryan's report is about was therefore not large and not zero:
UNMEASURABLE. Ruling 2 puts the command on the pose row.

### 23.1 What the row carries, and why there are three keys where the brief says two

`who` (the roster key, or a `track:` handle) and `policy` (the gaze policy's
kind) are stamped onto `state.body_pose` and onto the `body.pose` ledger row
from the relay's last command, at command cadence, exactly as ruling 2 asks.

**`who_at`, the command's own instant, is a third key and a deviation from the
brief's word.** The reason is the task next door: `who` ALONE IS A FOSSIL the
moment the relay stops commanding. A pose row written an hour after the last
gaze command would name a target the head is no longer being sent to, and a
reader joining on `who` would read a look that is not happening — which is the
surface task 217 has just finished removing from `/health`. It also separates
two blanks that one key collapses: `who_at is None` is "no command has ever
been sent", while an old `who_at` is "the last command was a while ago". A
published pair carries its stamp.

The three travel together and are written as explicit nulls rather than
omitted, because an absent key and a null key are different answers and only
one of them means "nothing was being commanded".

### 23.2 The ledger edge is now `moving` OR the target, and that is the load-bearing half

The state row is overwritten every frame, so it cannot answer a latency
question at all — one join over append-only rows is what ruling 2 means, and
those are the `body.pose` ledger rows, which fired on a `moving` change alone.

**A moving-only edge misses the case the question is about.** A head ALREADY IN
MOTION when the relay retargets writes no edge, so the first row naming him
would be whenever the head next happened to stop: a latency measuring the end
of an unrelated movement. The edge now fires on either cause and the row says
which in its own `edge` field (`"moving"` or `"who"`), with `was_who` beside
`was_moving`; the two causes have separate counters (`pose_edges`,
`pose_who_edges`). A reader comparing `moving` against `was_moving` to infer
why a row exists is a reader rediscovering an implicit discriminator, which is
how the `persons.tracker` counter was unreadable for its whole first use.

**The cost, stated before anyone censuses it:** pose row volume rises by
however often the relay retargets while the head is already in motion. That is
unmeasured on a live robot. gx10-1 has it in writing so a jump in a pose census
after the publish reads as 210's shape and not as a finding, and so no pose
rate is quoted across the publish boundary without naming which side it came
from.

### 23.3 The dependency is checked at construction, not read through a `getattr`

`BodyTelemetry.set_gaze_target` is a SETTER and the only way in. The telemetry
is built at `app.py:2431` and the relay at `:2499`, so the wiring arrives by
assignment, and a plain `telemetry.gaze_target = x` would walk straight past
the constructor's callable check.

That check is the whole protection against decision 67's shape: `app.py:2575`
handed `Moment` an object with no `depth`, `getattr(self._rest, "depth", 0.0)`
read 0 at every depth for weeks, and the reading that meant BROKEN was
identical to the reading that meant AWAKE. Here a wrong object would mean every
pose row says "nothing was being commanded" — a sentence this row exists to
make trustworthy. A relay that RAISES is counted on `gaze_target_errors` and
published, so three blanks from no relay and three from a broken one are not
one row.

### 23.4 Arms, and the red

13 arms in `tests/rules/test_pose_row_carries_the_look.py`, including:

* the **real `GazeRelay`** driven through `_push`, so the hand-written double
  cannot define the contract (the `Match` stub in seven files is why);
* a **real store join** — a `person.enter` ledger row in perception's own
  spelling, read back out with `query`, joined to the first pose row naming the
  same key, with the latency asserted as a NUMBER. A latency computed from what
  the test passed in would pass against a writer that stored nothing;
* a **dropped frame is still a command**: with no client attached the hub takes
  nothing and the target is recorded anyway, because `who` answers "what was
  the head told", not "what reached the body";
* the guards, each asserting BOTH the refusal and that the refused value was
  not installed.

**The reverse-apply, against the pre-210 moving-only edge:**

```
snapshot sha256 b5ff873c04ba8e6e bytes 40743
--- REVERSE-APPLIED: the moving-only edge (the pre-210 detector)
FAILED test_AN_ARRIVAL_JOINS_TO_THE_FIRST_POSE_ROW_AIMED_AT_HIM_AND_YIELDS_A_LATENCY
FAILED test_A_RETARGET_WHILE_THE_HEAD_IS_ALREADY_MOVING_WRITES_ITS_OWN_ROW
FAILED test_THE_TWO_EDGE_CAUSES_ARE_COUNTED_APART
3 failed, 10 passed in 0.39s
restored: bytes equal: True | git diff byte-identical to before: True
```

The join arm going red there IS §6.1's UNMEASURABLE reproduced: without the
target edge, nothing in the store names him.

## 24. Step 5: a new person gets a look

### 24.1 What a stranger got before this

Under `Explore` a face frame passes only inside a check-in window, and the next
check-in is drawn from `CHECKIN_S` = 30 to 90 s. So a person could walk in, be
detected, be minted, and watch a robot that had plainly seen them not turn its
head for up to a minute and a half. Under `Away` they got nothing at all.

§1 of this file measured RYAN's look and found it fine — the policy named him
at a median 1,463 ms over 24 arrivals — which is exactly why 210 is about the
two cases the census did not cover: the robot asleep (ruling 1, landed) and a
stranger (this).

### 24.2 The gate is the MINT, not a timer

Ruling 3's arms ask that "a ghost that never reaches the 2 s age gate is
glanced zero times". That is implemented as a key-space test and not a clock:
perception mints `anon:<pid>` (or resolves `id:<name>`) once a track has earned
it, so a `track:` handle is a candidate that may be a coat on a chair.
**gx10-1's replay arm caught the arrival WAKE firing on exactly such a handle
19 s before its person minted** — two wakes for one arrival, ruling 1's own
amendment. Reusing that gate here means the ghost case holds by construction
rather than by a 2 s timer somebody has to keep correct, and a track flickering
three times in ten seconds draws ONE glance because the first writes the focus
history the other two read.

### 24.3 `Away` never glances at the person it is avoiding, and the first cut did

`Away(who=X)` means "explore, avoiding X's bearing; never pass X's frames". X
is also the who most likely to have NO focus history on a fresh process —
the robot has been avoiding them, so it has never sent the head to them —
which is precisely the condition the glance fires on. **The first cut glanced
at X**, which is the policy doing the one thing it exists to refuse. Caught by
its own arm, written because the ruling names `Away` beside `Explore` and the
arm asked what `Away`'s own `who` should do; not caught by review.

### 24.4 The decisions inside the arms

* **The focus history is written WHERE THE FACE IS SENT, not where it is
  seen.** Frames dropped under `Follow(other)` must not write a history that
  then suppresses the glance the stranger never got. Its arm would pass every
  other arm in the file, which is why it is there.
* **`GLANCE_HISTORY_S = 600.0` is not a new number**: it is task 36's
  `person.reappear` refractory, kept by ruling 1(c), so a person who steps out
  and returns inside ten minutes is the same visit to the head as to the
  roster. Declared in `gaze_policy.py` rather than imported because `brain`
  must not import `perception`; the two are held together by a comment and by
  the arm that names the precedent.
* **Asleep, the glance is refused and COUNTED.** Every policy stops asleep and
  the head drifts centred (RYAN-DECISIONS 68); a glance is a push like any
  other. The stranger is not ignored — ruling 1's rest wake ends the sleep on
  the arrival EVENT and the glance follows once the eyes are on.
  `glances_refused` exists because a `glances: 0` on a sleeping robot and a
  `glances: 0` on a broken glance are the same number.
* **The check-in path is untouched**: the glance is OR'd in beside it, never
  instead of it, and an arm asserts a check-in still passes faces afterwards.
  A fix that replaced the clause would pass every other arm and quietly retire
  the room-watching policy.

### 24.5 The red

13 arms in `tests/rules/test_social_gaze_arrival_glance.py`; **11 go red on the
pre-210 driver** by reverse-apply (the two that stay green are the
`Follow(other)` refusal and the synthetic-target case, which are unchanged by
design), restored byte-identical.

One EXISTING arm was repaired rather than deleted:
`test_social_gaze_rest.py::test_at_resting_a_checkin_cannot_pass_a_face_either`
used a labelled face, which now draws the arrival glance on its first frame —
nothing to do with its subject, the rest gate. It uses an unlabelled face and
points at the new file. One property, one owner; the alternative, weakening its
first assertion, would have left the rest gate pinned by a test that passed for
a new reason.

## 25. The receipt

**FULL, and the reason is one path**: `perception/src/perception/row_keys.py`
is in the span, because the two row_keys modules are deliberate twins and step
3's three pose keys land in both in one commit. That is what brief 210's
acceptance already expects.

**gates210 GREEN**: 2026-10-17T17:50:58Z → 18:55:54Z, `sum-of-exits 0 over 5
gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0`.

* test: **9,209 passed**, 14 skipped, 13 deselected, 1 xfailed in 547.54 s
* test-overlay: **34 passed** (`test_perception_sev.py` under
  `opencv-python-headless==5.0.0.93`)
* test-orders: 9,209 passed in each of the three orders (551.32 s, 545.87 s,
  547.68 s)
* test-clock: `OK: the 5 known artefacts and nothing else` at +30, +180 and
  +400 days, and no literal in `tests/` inside a window the clock walked past
* `dirty-lines` 0 at both ends; `foreign=0` at every census; `nvrm-in-window 0`
  against 1,755 kernel lines since boot by the same `--since` form
* armed through `tools/arm_watcher.sh` (`--ceiling 5100`), absolute path and
  `WorkingDirectory` from the launcher, first log lines read before it was
  called started; `ARM_WATCHER DONE ... status=0 at=18:55:54Z`

Announced per run to gx10-1 directly with the tree
(`0d041bce4cb55edcb140e8ddd82f1db28ee530ea`) and the due time (19:25Z), the due
time carrying the ceiling plus the union suite.

### 25.1 The skip set, named — and why two boxes' counts are not comparable

**A bare `passed` compares two denominators.** gx10-1 reconciled its own two
runs this hour as 9199+15 and 9198+16, both **9214** on passed+skipped: the same
set of tests, one moved between buckets by the environment. My 9,209+14 =
**9,223** is a different tree and a different box and is not comparable to
either as a raw number.

What this receipt could NOT run, by name:

* **the 2 replay-marked tests** (`tests/replay/test_perception_gate.py`): the
  recordings live only in gx10-1's `~/bench-archive/31` by the 5 MB rule, so
  they skip here and a green on this box is silent about them. This is the
  replay arm brief 210 asks to be named, and it is owed from gx10-1 against
  origin's tree.
* the `live`-marked set, deselected and out of scope as always (162).

**The cv2 overlay set is NOT owed from gx10-1.** A FULL receipt runs it as its
third gate, and those are the same 34 tests gx10-1 ran as a baseline — so that
half is reproduced here on the tree that carries the change, and gx10-1's run
is a second independent reading rather than a gap.

### 25.2 gx10-1's prediction, and its confirmation on this tree

Before this receipt finished, gx10-1 predicted from its own side that three
constants added to `perception/row_keys.py` could not red either replay set,
and that if anything reds it would be `tests/rules/test_row_shapes.py` — "your
gate, not my replay arm". Checked here against the actual tree: that file is in
the main suite, the main suite is green, and the only files naming `POSE_WHO`,
`POSE_POLICY` or `POSE_WHO_AT` are the two row_keys twins and the two new test
files. The prediction was right, and it was derived rather than guessed — but
it is not a substitute for the replay run, which stands as owed.

### 25.3 THE REPLAY ARM IS GREEN, and the subject was verified before the count

gx10-1, 2026-10-17T19:02:10Z, against a worktree rebased onto origin/main
`22142571` (tree `4ec5894f`, carrying `d09a289d` and `866862fd`):

```
subject: /dev/shm/hx218m/perception/src/perception/row_keys.py
POSE_WHO present: True   POSE_POLICY: True   POSE_WHO_AT: True
tests/replay/test_perception_gate.py  ->  2 passed, 1 skipped, 9254 deselected in 29.38s
```

**The `__file__` assertion and the three `hasattr` checks are the reason this
reading means anything**, and they are there because of the subject-split
gx10-1 hit on its own tree an hour earlier: with the live venv and no
`PYTHONPATH`, a worktree run collects the worktree's TESTS and runs them
against the LIVE TREE's code, and 14 failures inside its own new files read
exactly like a broken change. "The replay tests pass" is worthless if the
module under them is the other tree's; here the import resolved inside the
worktree and the three constants were present, so the 2 passed is about this
change. The 1 skipped is the overlay guard, as always.

gx10-1 also re-ran the cv2 overlay set on that same tree — **34 passed** in
27.78 s — not because it was owed (25.1: a FULL receipt covers it here) but
because that is the set where `perception/row_keys.py` is actually exercised,
so there is now a reading of it on a tree carrying 210 AND 218 rather than
either alone. The same 34, measured twice on two trees.

**210's last owed item is closed.** Everything brief 210 asks of the two boxes
for steps 3 and 5 is in this file: the arms, the reverse-applies, the FULL
receipt, the named replay arm, and the 3.1 row.

## 26. The architecture of record

**Audit row 3.1 moved** (the gaze policy, rest scaling, the sleep pose): it now
records that the look is measurable from the pose row and that a new person is
glanced at on arrival, with the mint gate and the `Away` exclusion named, and
marks both IN THE TREE and NOT YET LIVE until gx10-1's next gated restart.
Section 14's `Dated` line says 3.1 was moved by 210 steps 3 and 5.

## 27. Owed after this

1. ~~The replay arm from gx10-1~~ **CLOSED 19:02:10Z, green, section 25.3.**
2. **Step 4**, gx10-1's: his next three arrivals read for arrival-to-first-look
   latency — which step 3 has just made readable — as two populations, asleep
   and awake, under Ryan's 01:11Z ruling. The query joins `person.enter` to the
   first `body.pose` row whose `who` is his roster key, and reads
   `who_at - arrival` for the command and `received_at - arrival` for the
   body's own answer. Both are in the row now; neither was before.
3. **The first live reading of the glance**: `glances`, `glances_refused` and
   `focus_known` on `/health`, read after the restart that carries this. A zero
   in the first with a zero in the second is an empty house; a zero in the first
   with the second climbing is a glance that is not reaching the head.

---

## 28. Step 4 (gx10-1, owed since 218's publish): the look does NOT lag the decision — max 181 ms over 14 arrivals

*Measured here* on gx10-1, 2026-10-19, store opened read-only throughout. Read by
an agent of this session; **four load-bearing figures re-derived by the session
itself** before anything was written here (28.7).

### 28.1 The publish instant, and why every population is bounded on `id`

210's code went live at **2026-10-17T19:26:42.666Z**, ledger id **2057011**,
commit **`7a36eacf`** — the first `brain_started` row whose `$.commit` contains
both 210 commits by `git merge-base --is-ancestor`. The boot before it
(`56ac9fb3`) contains neither. Corroborated two further ways: the last pre-210
pose row is 19:26:39.299Z and the first row carrying the new `edge` key is
19:26:43.264Z, so the boot row sits **in the gap**; and results 218 §6.3 *(read
from the record)* puts the restart at 19:26:41Z.

Populations are bounded `id > 2057011`, **not on `ts`** — that sidesteps all
three timestamp traps at once (T-against-space, epoch-against-text, the
boundary-second `Z`) and is monotonic with insert order.

### 28.2 The pose row as it exists, and the volume rise that was "unmeasured live"

Writer `brain/src/brain/body/telemetry.py` (`body_pose_row()` / `pose()`),
`writer='brain.body'`, `source='gateway'`, event `body.pose`. **The three keys
210 step 3 added are `who`, `policy` and `who_at`** — brief-side memory had the
third as unknown; it is `policy`, and `who_at` is the latch (a float epoch). The
**ledger** row carries two further step-3 keys the state row does not: `edge`
and `was_who`. All 14 keys present on all 32,237 post-publish rows.

The edge fires on `moving != was_moving` **OR** `who != _pose_who`, and
`_pose_who` starts at a sentinel rather than `None`, so a process's first pose is
always an edge.

**The rise is +0.050 %, so the brief's "volume rises by that rate, unmeasured
live" does not bite:**

```sql
SELECT COALESCE(json_extract(json,'$.edge'),'<NULL>'), COUNT(*) FROM ledger
 WHERE source='gateway' AND json_extract(json,'$.event')='body.pose' AND id>2057011 GROUP BY 1;
```
`edge='moving'` **32,221**, `edge='who'` **16**, total **32,237**; the all-time
control without the bound adds 941,257 `<NULL>` rows (the pre-210 population), so
the bound filters. 996.4 rows/h over the 32.35 h span; 2,302.6 per *connected*
hour over the 14 clock-hours that contain a pose row.

**9 of the 16 who-edges fired with the head already in motion** — the exact case
step 3's deviation from the brief was written for, firing live. The sharpest pair
is 223 ms apart under `explore`, a `track:` key promoted to his `id:` key
mid-sweep.

### 28.3 The arrival population: 15, all his, closed with no remainder

`person.arrive` does not exist (the census was run first; its NULL-`$.event`
bucket was printed first and resolved — 1,112 rows key on `$.job`, and 2,470 are
`model_gateway` whose `json_type(json)` reads **`text`** against `object` for all
21 other sources, i.e. the double-encoding and not a missing key).

`person.enter` is **not** an arrival count. Re-using results 210 §2.1(b)'s
leave-gated walk rather than inventing one, on his rung: stream rows **73** =
enter 45 + reappear 12 + leave 16; **leave-gated arrivals 15**;
redundant-while-present 42; **15 + 42 = 57 = enter + reappear, closed with no
remainder**. Exactly **one** distinct `id:`-rung key and one `$.pid` across all
73 (key sha8 `dbbcf678`; the key itself never printed).

**The brief's own caution did not hold.** This session told the agent that fewer
than three qualifying arrivals was the likely answer, with the Pi off and Ryan
asleep, and that stretching the population to reach three was the failure mode.
There were **15** — the body was connected for 32 h after the publish. The
caution was right to be written and wrong on the facts.

Two properties read at the writer, not assumed: all 45 `id:`-rung enters carry
`retired_from` on the `anon:` rung, which is a **write-time redirect stamp**
(`perception/room.py:1283-1292`) and not an arrival property — the row that says
`id:` was *emitted* saying `anon:`. And a **shape control before the join**,
because that redirect could have broken it: 1 distinct `id:` `who` on pose rows,
1 distinct `id:` `key` on arrival rows, exact-join matches **1**.

### 28.4 THE VERDICT: not the head's execution

Look = first `body.pose` ledger row after the arrival whose `who` is his key.
Decision = first `social.gaze_policy` row naming him.

* **first-look latency, fresh looks only: n=14, min 27 ms, p50 1,509.5 ms, max 15,212 ms**
* **policy-decision latency: n=15, min 2 ms, p50 1,454 ms, max 48,418 ms**
* **paired look − decision: n=14.** Look after the decision on **11 of 14** —
  min **25 ms**, **p50 58 ms**, **max 181 ms**. Look *before* any policy row
  named him on **3 of 14**, all three with `look pol='explore'`: an Explore
  check-in reached him before the Follow flip. **Execution lag ≥ 1,000 ms: 0 of 14.**
* **the latch at every look row is fresh, 0.006 s to 0.161 s** — no look latency
  rests on a stale `who`.

**So by the brief's own branch, the next brief is NOT about the head's
execution.** And the rows say where it is instead: **when the response is slow,
the decision is slow with it.** The one slow arrival read decision 15,162 ms and
look 15,212 ms — **50 ms apart, the robot awake** (`openness='available'`, not
resting). Another put the head on him at 1,752 ms while the Follow flip took
48,418 ms; a third took 27,544 ms to a policy row with the head already on him.
The slowness lives **upstream of the gaze relay, in whatever produces the
policy** — the `moment` → `openness` → `render` path — which is the brief's
"somewhere not yet named".

That slow case was checked against the edge-driven-writer trap before it was
reported: three pose rows at +3.26 s carry `who=NULL` under `explore`, proving
the head was demonstrably **not** on him, and the 11.9 s silence after them is
safe only because a retarget would have fired a `who` edge and none did.

**One arrival in 15 was asleep, and it is the FAST one.** `social.openness` reads
`resting` until +1,217 ms, then `available` (`why='focus'`), then `engaged` at
+1,725 ms; the look landed at **1,627 ms**. The robot woke and had its head on
him inside 1.63 s — faster than the awake median.

**The brief's rest premise did not hold and was repaired rather than worked
around.** `social.gaze_policy` carries **no rest field**: a key-presence census
over all 670 post-publish rows gives `policy` 670, `from` 670, `event` 670, `who`
158, `dwell_s` 49. There is no per-decision rest row anywhere. The nearest true
thing is `social.openness` (74 rows), whose value is literally what `render`
tests. It is edge-driven, so it is carried forward **per boot, never across one**,
with a control: `$.from` equals the previous row's `$.openness` on **73 of 73**
consecutive pairs, 0 breaks. `openness == 'resting'` at **1 of 15** arrivals, and
the independent `body.rest` route agrees **to the row**.

**5 of the 15 first-look rows are `edge='who'` rows** — a moving-only edge would
not have written them, so a third of these latencies would otherwise have been
"whenever the head next happened to stop". Step 3's deviation earned itself.

### 28.5 The latch-age distribution, the synthetic exclusion, and 224's zero exposure

The synthetic predicate comes from the writer, not a guess: `tick()` returns a
synthetic frame only under `Explore`/`Away`/`Orient`/asleep, and **`Follow` and
`Glance` push none**; a synthetic carries no `who`, so under `explore`
`who IS NULL` ⟺ synthetic. Live policies on pose rows are only `follow` (28,762)
and `explore` (3,464), so that predicate covers the whole live population.

| class | n |
|---|---|
| no command at all (`who_at IS NULL`) | 11 |
| **SYNTHETIC — excluded** (`policy='explore' AND who IS NULL`) | **3,448** |
| real face pushes — the latch population | **28,778** |
| | 11 + 3,448 + 28,778 = **32,237, closed** |

| population | n | p50 | p90 | p99 | max | >60 s |
|---|---|---|---|---|---|---|
| all with a latch | 32,226 | 0.076 | 0.265 | 324.835 | **1,905.958** | 681 |
| **excluding synthetics** | **28,778** | **0.068** | **0.237** | **2.968** | **41.636** | **0** |
| the excluded synthetics | 3,448 | 0.133 | 307.221 | 1,136.864 | 1,905.958 | 681 |

**The exclusion is the whole distribution**: with synthetics in, p99 is 324.8 s
and the max 1,906 s; without, nothing exceeds 60 s. The excluded tail **is** the
fault results 224 §6 measured (166 of 195 explore rows, mean 154.5 s, max
336.9 s); this tail is longer only because the window is 32 h rather than one
session.

**AND THIS IS THE PRE-224 CODE, which was nearly published as current.** 224's
latch validation landed at `dbc4511d`, which by `merge-base --is-ancestor` is in
**none** of the three boot commits any of the 15 arrivals ran on. Split at the
first post-224 boot (id 2198567, 2026-10-19T06:11:05.577Z): **pre-224 32,237 pose
rows, post-224 0.** So **224's latch fix has had ZERO live exposure.** The zero is
"body off", not a broken instrument: `body.pose` stopped at
2026-10-19T03:47:52.663Z while the brain is demonstrably alive, and the positive
control for the zero is the identical query with only the `id` bound changed,
which returns 32,237.

### 28.6 Four further findings, each with its denominator

1. ~~**The pose row cannot measure an unnamed person's look at all**, because two
   components spell the tracker rung differently.~~ **RETRACTED THE SAME HOUR,
   2026-10-19 11:49:54Z, BY READING THE FUNCTION IT IS ABOUT.** The figures are
   right and the conclusion was pre-224 code stated in the present tense.

   `frame_who` reads the frame's own `who` **first** and returns it unchanged
   when present; the `label` → `track:<track_id>` ladder is reached **only** when
   there is none. And perception writes it: `perception/gaze.py:1064` is
   `who=entity.key`, the entity's own roster key, placed on the frame at `:490`,
   so `anon:` and `tr:` arrive spelled perception's way. **Task 224 closed this**,
   and the function's docstring says so explicitly ("all three rungs arrive and a
   `Follow('anon:…')` matches the person it is about"). The surviving `track:`
   fallback is **deliberate, for a case neither box had considered**: *"FOR A
   BRAIN THAT RESTARTED BEFORE PERCEPTION, NOT FOR A MISSING KEY"* — the two
   processes publish independently, so a brain can be handed frames from an older
   perception that carry no `who`. So `test_social_gaze_policy.py:831`'s `assert
   TRACK_WHO_PREFIX == "track:"` pins an intentional legacy path, and a guard
   asserting the two constants EQUAL would red on correct code.

   **The 12 `track:` rows against zero `anon:` ever are finding 1 of this list
   and finding 5 below being the same fact**: they are 224's zero live exposure
   showing through, the fingerprint of an unexercised fix, not a contract that
   can never match. **This section contained its own refutation** — "224's latch
   fix has had zero live exposure" sits in §28.5, two subsections above, and this
   session did not notice that the first explains the second. A ratio that tidy
   was a reading to re-derive.

   gx10-2's provenance for it was also checked rather than taken, and is wrong in
   the other direction: `git log -S'track:' --reverse` on that file gives
   **`0365c8fd`** (2026-09-30), and `3cf370a4^` already holds three occurrences,
   so the 2026-10-09 namespace repair did not introduce the spelling — it
   inherited it and promoted it into a named constant. **Neither box should brief
   this**; what stays owed is 224's exposure, which is one window and not two.
2. **49 `glance` decisions reached 0 pose rows** (0 of 32,237 carry
   `policy='glance'`). Pre-224 that is consistent with two mechanisms at once —
   the glance pushed nothing, or the stale latch never recorded the kind — and
   **these rows cannot separate them.** Recorded as an open pair, not a cause.
3. **A latent instrument hazard with measured zero exposure**: under
   `Away(who=X)` a synthetic push would latch `who=X` from the policy fallback,
   stamping "the head was aimed at X" on a sweep whose purpose is to avoid X.
   Live exposure **0** — no `away` row in either census. Written down before an
   `Away` ever fires.
4. **`edge='who'` labels only a LONE target change**: `edge = "moving" if moving
   != was else "who"` collapses a simultaneous change into `moving`, so 10 of the
   15 first-look rows read `edge='moving'` with `who` changed. A reader counting
   retargets by `edge='who'` undercounts; `was_who != who` is the right
   predicate and the row carries it.

### 28.7 What this session re-derived, and one naming precision

Four figures re-run here rather than taken (*measured here*, 11:42–11:44Z):

* the claimed **maximum** execution lag: rows 2152648 → 2152655, **181.0 ms** exactly;
* **0** post-224 pose rows against the **32,237** control;
* **one** distinct `id:`-rung key over 73 stream rows (the rung spread including
  leaves reads `id:` 73/1, `anon:` 42/11, `tr:` 19/15; the agent's 57/26/15 is
  the same walk with the leaves excluded, which reconciles);
* the rest rows.

**And a precision that nearly became a false correction of mine.** The report
names the rest instrument `rest_watch`. There is **no `rest_watch` event** —
0 rows all-time, and it is not a `state` key — so a census of event names reads
it as an instrument that does not exist. It is the **WRITER** string:
`brain.body.rest_watch`, whose event is `body.rest` (9,305 rows all-time, 301
since the publish, `resting` present on 301 of 301). The row cited at
2026-10-19T11:37:13.751Z **exists**, id 2201867, and the flip dated
2026-10-17T23:50:04.055Z exists, id 2092459. So every figure stands and the fault
is one word in prose — but this session censused the EVENT name and was one step
from recording a correct reading as fabricated. Two readers right about different
referents, which is why the writer and the event are both named here.

One instrument fault of this session's own, in writing this very section: the
post-write assertion that the new heading appeared exactly once used the pattern
`"## 28."`, which also matches inside `"### 28.1"`, so it counted **9** and
raised — *after* the file had already been written correctly. A pattern wider
than its subject, with the extra hazard that a post-condition failing after its
write reads exactly like a write that did not happen. Re-checked anchored
(`^## 28\.` → 1, `^### 28\.` → 8) with the matches printed, and `comm -23`
against HEAD showing **0** removed lines.

The report's own six instrument faults are kept in its hand-back rather than
restated; the one that mattered to this record is that it first populated the rest
column from `body.rest` nearest-before (staleness to 270.5 s) — a reconstruction
the brief had excluded — and repaired it by censusing which rows carry a rest key
at all. On the asleep arrival the two routes agree on the boolean, but `body.rest`
dates the wake **11.5 s later** than the decision's own read, so the
reconstruction would have mis-stated the mechanism while getting the verdict right.

### 28.8 What step 4 does NOT say

It is a verdict about **the enrolled resident on the `id:` rung**: 15 arrivals,
one person, one key, 2026-10-17T19:26Z → 2026-10-18T23:38Z, **all on pre-224
code**. It says nothing about an unnamed person's look, and finding 1 above is
why it structurally cannot. The brief's "if the look lags the decision by
seconds, the next brief is about the head's execution" resolves to **no**; the
positive claim about where the latency does live (upstream of the relay, in the
policy producer) is read off three slow arrivals and is a direction for a brief,
not a measured cause.
