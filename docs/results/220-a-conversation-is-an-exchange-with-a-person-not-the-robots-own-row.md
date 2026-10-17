# Results 220: a conversation is an exchange with a person, not the robot's own row

Brief: `docs/tasks/220-a-conversation-is-an-exchange-with-a-person-not-the-robots-own-row.md`
(origin `99a501b8`). Box: **gx10-2** owns the code and the rest of this file.
**This first section is gx10-1's**, written under 148's rule that a box owning
one half of a task appends its own section, and it is the live reading the brief
asks for. Third person throughout.

Sections 2 onward are gx10-2's and are not written yet.

---

## 1. The live reading: six ended passes, none of them a conversation (gx10-1)

Ryan reported at about 20:1xZ on 2026-10-17 that "the robot got three
'conversation ended' prompts in a row". The planning session asked for the
reading at 20:5xZ with a hypothesis to test: that the robot's own three
utterances that evening each counted as a conversation that then ended, so
`arm`'s false-to-true edge fired once per robot utterance with nobody having
spoken to it.

**Read 2026-10-17 20:58Z to 21:10Z** on gx10-1, live tree `7a36eacf` (tree
`d7f804d2`, `git status --porcelain` 0 lines), the brain store
`~/.local/share/hexapod/hexapod.db` opened `mode=ro` only. The measurement was
taken by a sub-agent of the gx10-1 session; **every figure in the tables below
was then re-derived by the session itself** with its own queries, and the four
code citations were read by eye in the live tree. Nothing was written to the
tree. Provenance is marked per figure: measured here, or read from the code.

### 1.0 The brief's citation was the wrong file, and the correction matters

The 20:5xZ request cited `mind/src/mind/inner_life.py:371-375`. **That path does
not exist**; `mind/src/mind/` holds no `inner_life.py` at all. The file is
**`brain/src/brain/mind_loop/inner_life.py`**, where the line numbers happen to
land on the right arm. Read in the live tree, `:370-375`:

```python
was_ended = bool(levels.get("ended"))
if r.scene_ended != was_ended:
    levels["ended"] = r.scene_ended
    changed = True
    if r.scene_ended and not was_ended:
        armed[TRIGGER_ENDED] = r.scene_ts or True
```

`TRIGGER_ENDED = "conversation_ended"` (`:93`), `TRIGGERS` (`:150`), spent at
`:419-421`. The correction is recorded because the agent's brief resolved a bare
filename to a module in the wrong package and a reader who trusted it would have
reported the arm as `mind`'s when it is the brain's mind loop — and because
brief 220 on origin now names the real path.

### 1.1 The four code facts the reading rests on (read in the live tree)

| fact | file:line | value |
|---|---|---|
| the ended window | `brain/src/brain/social/rows.py:159` | `ENDED_QUIET_S = 25.0` |
| the four-clause verdict | `brain/src/brain/social/scene.py:173-194` | `runs_in_flight > 0 or speaking or onset_busy` is False; `since_last_turn_end_s` not None; `>= ENDED_QUIET_S` |
| the fourth clause's reading | `brain/src/brain/social/scene.py:735-736` | `query("turns", where={"role": "user"}, order="id desc", limit=1)` |
| the arm | `brain/src/brain/mind_loop/inner_life.py:370-375` | the false-to-true edge above |

`scene.py:735-736` carries **no filter on `source` and no filter on
`session_id`.** Both omissions are load-bearing and they are not the same
omission; see 1.5.

### 1.2 The six passes

Correct JSON path read at the writer (`inner_life.py:1141-1156`), not guessed:
`source='route'`, `$.event='mind.inner_life'`, `$.trigger`. `json_type(json)`
is `object` on all 354 inner-life rows, so the payload is not double-encoded.

```sql
SELECT id, ts, json_extract(json,'$.at') AS at_epoch,
       json_extract(json,'$.run_id'), json_extract(json,'$.state'),
       json_extract(json,'$.ms'), json_extract(json,'$.effects')
FROM ledger
WHERE source='route' AND json_extract(json,'$.event')='mind.inner_life'
  AND json_extract(json,'$.trigger')='conversation_ended'
  AND ts >= '2026-10-17T17:00:00' ORDER BY id;
```

**SIX passes in four hours, not three** (measured here; `$.at` is the pass
instant, the row `ts` is the write after the run):

| # | id | pass instant (`$.at`) | run_id | state | ms | effects |
|---|---|---|---|---|---|---|
| 1 | 2053655 | 18:58:42.717Z | `r42c069fb1fe3` | FINAL | 2191 | `{}` |
| 2 | 2056494 | 19:23:06.336Z | `r6af1868afbe2` | FINAL | 3199 | `{}` |
| 3 | 2058190 | 19:39:14.515Z | `rb8aaca094c46` | FINAL | 3037 | `{}` |
| 4 | 2066524 | 20:15:17.820Z | `r03df5b10bc97` | FINAL | 49611 | `{}` |
| 5 | 2066720 | 20:17:31.736Z | `rb6ad772a2112` | FINAL | 1938 | `{}` |
| 6 | 2067694 | 20:23:46.467Z | `r1ec685311ded` | FINAL | 2176 | `{}` |

`effects {}` on **6 of 6**: six engine passes returned nothing applicable, one
of them after 49.6 s of model time. The sub-agent's prose said five of six while
its own table said six; the session re-ran the query and the answer is six, so
the table above is the measurement and the prose was the error.

**`blocked` and `capped` are ABSENT, not false.** The key set on all six rows is
exactly `event, at, trigger, why, effects, run_id, state, ms, malformed,
discharged`; neither key exists on any of them, so none of the six was a block
or a cap. `why` is "the conversation ended" on all six, `discharged=1`,
`malformed=0`.

### 1.3 Both denominators

| population | count |
|---|---|
| `trigger='conversation_ended'` all-time | **145** |
| the same since 214 went live (the 07:22:21.355Z restart) | **7** |
| inner-life rows in the four-hour window | 8 (6 ended, 1 briefing, 1 quiet_pressure) |
| inner-life rows today, all triggers | 22 |
| all-time inner-life rows, all triggers | 354 (`conversation_ended` 145, `briefing` 89, `scene_change` 85, `quiet_pressure` 35; the NULL bucket is empty) |

The seven post-214 passes are the six above plus one at 07:46:57.162Z, which did
produce effects (NOTE, REFLECT, IDEA). So this evening is **the first evening on
which 214's conversation block was handed to anything**, and six of the seven
live exercises of that path are the six in this table.

### 1.4 The human-turn census, with its corrected query

The discriminator for the hypothesis is whether anybody spoke to the robot. Per
`row_keys.py:2357-2371`, **`turns.role='user'` is not "Ryan said this"**: his two
channels are `HIS_TURN_SOURCES = ("voice", "web")`, and `social`, `presence` and
`NULL` are the robot's own.

The first attempt at this census used a `datetime()` bound, which renders
space-separated (`2026-10-17 18:58:42`) against ISO-T stamps
(`2026-10-17T18:58:42.717Z`); the comparison silently admitted every row and
returned 55 of 62, which is the all-time-today count wearing a window's name.
It was caught against the stamps and re-derived. **The corrected query:**

```sql
SELECT COUNT(*) FROM turns
WHERE role='user' AND source IN ('voice','web')
  AND ts <= :pass_at
  AND ts >= strftime('%Y-%m-%dT%H:%M:%S', :pass_at, '-600 seconds');
```

| pass | his turns in the 600 s before | all `role='user'` rows in that window | their sources |
|---|---|---|---|
| 1 | **0** | 1 | `presence` |
| 2 | **0** | 1 | `social` |
| 3 | **0** | 0 | — |
| 4 | **0** | 1 | `social` |
| 5 | **0** | 2 | `social`, NULL |
| 6 | **0** | 3 | `social`, NULL |

**Zero of his turns before any of the six.** Non-zero control, so the filter is
not blind: 8 `voice` rows today after 17:00Z (19:51:39.472, 19:52:02.508,
19:52:34.957, 19:52:36.746, 19:52:37.678, 19:52:38.876, 19:53:30.896 and one at
21:05:34.971, lengths 2 to 46 characters), and **4,170** `voice`/`web` user
turns all-time as of the 21:13Z re-derivation (4,169 at 20:5xZ; the one that
arrived between the two readings is the 21:05:34.971Z turn, which is also the
subject of 1.8). The nearest of those to any pass is 21.8 minutes away from pass 4.
Before passes 1 to 3 his last turn was **08:32:12.021Z, 10.4 hours earlier**.

**And the microphone was muted through every one of the six** (measured here from
the `console`/`robot_action` mute rows): the 08:32:14.218Z mute held until
19:51:24.409Z, and the mute from 19:54:20.439Z held through passes 4, 5 and 6.
No turn of his was physically possible at any of the six instants. This is a
second, independent route to the same conclusion as the census, and it does not
share the census's failure mode.

### 1.5 Testing the hypothesis: right about the mechanism, wrong about the third stamp

The three autonomous utterances and the `role='user'` row that preceded each
(metadata only):

| utterance | spoken | the row that set the clock |
|---|---|---|
| 9657 assistant 18:57:32.528Z | 1,940 ms | 9656 18:57:30.427Z `source='presence'` |
| 9661 assistant 19:20:49.048Z | 76,900 ms | 9660 19:20:33.061Z `source='social'` |
| 9668 assistant 19:39:39.666Z | 2,480 ms | 9667 19:39:37.414Z `source='presence'` |

Utterance plus `ENDED_QUIET_S` against the pass instant:

| pass | claimed cause | + 25 s | pass instant | residual |
|---|---|---|---|---|
| 1 | 18:57:32.528Z | 18:57:57.528Z | 18:58:42.717Z | **+45.19 s** — inside one 60 s arming tick |
| 2 | 19:20:49.048Z | 19:21:14.048Z | 19:23:06.336Z | +112.29 s raw; `speaking` is a clause and that reply played 76.9 s to about 19:22:05.95Z, so the earliest the edge could turn is 19:22:05.95Z, leaving **+60.39 s**, one tick |
| 3 | 19:39:39.666Z | 19:40:04.666Z | 19:39:14.515Z | **−50.15 s: the pass PRECEDES the utterance** |

**The hypothesis partly reproduces.** Passes 1 and 2 sit where it puts them.
Pass 3 cannot have been caused by the 19:39:39Z greeting, because it fired
50.15 s before it.

**The sharper finding is what did cause pass 3.** The only `role='user'` row
before it is **9662 at 19:23:06.351Z — pass 2's own wake turn**, written 3 ms
after pass 2's instant, in session `reachy-iv`, `source IS NULL`, 106
characters. Every pass writes such a row, and `scene.py:735` reads the newest
`role='user'` row in **any** session from **any** source. So the faculty arms
itself: pass 2's wake turn opens a window that closes 25 s later into the edge
pass 3 spends. Passes 4, 5 and 6 are that chain running three deep in
**8 min 29 s** (20:15:17.820Z, 20:17:31.736Z, 20:23:46.467Z).

This is why the source filter alone is not the fix. The robot's remark and its
greeting are caught by `source IN HIS_TURN_SOURCES`; **the inner life's own wake
turn is `source IS NULL` and would still be read**, so the session filter is the
half that stops the faculty feeding itself.

**Stated as inference, not as measurement:** nothing persists the false-to-true
transitions (1.7), so attributing pass 3 to pass 2's wake turn is a derivation
from the only candidate row in the window, not a recorded edge. The same holds
for passes 5 and 6.

Per-run turns, joined on `turns.run_id` (a real column with its own index
`turns_run`, so this is a clean join and not a stamp window) — **exactly 2 rows
per run, 6 of 6**, all session `reachy-iv`, all `source IS NULL`, ids, stamps
and character lengths only:

| run_id | his-side row | chars | assistant row | chars |
|---|---|---|---|---|
| `r42c069fb1fe3` | 9658 18:58:42.720Z | 106 | 9659 18:58:44.907Z | 45 |
| `r6af1868afbe2` | 9662 19:23:06.351Z | 106 | 9663 19:23:09.276Z | 28 |
| `rb8aaca094c46` | 9664 19:39:14.518Z | 106 | 9665 19:39:17.435Z | 28 |
| `r03df5b10bc97` | 9689 20:15:17.825Z | 106 | 9690 20:16:07.334Z | 1374 |
| `rb6ad772a2112` | 9691 20:17:31.853Z | 106 | 9692 20:17:33.608Z | 18 |
| `r1ec685311ded` | 9693 20:23:46.473Z | 106 | 9694 20:23:48.330Z | 18 |

A second route confirming the no-source-filter half, independent of the stamps
above: the live `state.social.scene` row at 21:01:28.676Z read
`conversation.since_last_turn_end_s = 637.049`. That subtraction lands on turn
**9695, `source='social'`** — the robot's own. The clock was measuring the robot
at the moment of the reading.

### 1.6 What 214's block contained: 0 of 12 turns were his

214's block is appended only for this trigger (`inner_life.py:1102-1118`,
`_frame_for`), so all six received one. Reconstructed by re-running
`deliver.conversation_lines`' own logic (`deliver.py:763-828`, gap
`CONVERSATION_GAP_S = 300.0` at `:754`, ceiling `GROUNDING_TURNS = 12` at
`:167`, head `"## The conversation that just ended"` at `:757`) over the `turns`
table, with the anchor taken as `scene.ts - since_last_turn_end_s`, both terms
from one reading. Attribution follows `deliver.attribute_turn` (`:674-695`) and
`ROBOT_GROUNDING` (`:147-154`: `social`, `presence`, `iv_proposal`,
`iv_proposal_deliver` are the robot's).

| pass | anchor | newest `reachy` turn | rendered | turns | his | the robot's |
|---|---|---|---|---|---|---|
| 1 | 18:57:30.427Z | 18:57:32.528Z | yes | 2 | **0** | 2 (9656 `presence` 91 ch; 9657 assistant 60 ch) |
| 2 | 19:20:33.061Z | 19:20:49.048Z | yes | 2 | **0** | 2 (9660 `social` 198 ch; 9661 assistant 1,085 ch) |
| 3 | 19:23:06.351Z | 19:20:49.048Z | yes | 2 | **0** | 2 (the same two rows as pass 2) |
| 4 | 20:14:51.590Z | 20:14:53.587Z | yes | 2 | **0** | 2 (9687 `social` 198 ch; 9688 assistant 18 ch) |
| 5 | 20:15:17.825Z | 20:14:53.587Z | yes | 2 | **0** | 2 (the same two rows as pass 4) |
| 6 | 20:17:31.853Z | 20:14:53.587Z | yes | 2 | **0** | 2 (the same two rows as pass 4) |

**0 of 12 rendered turns across the six blocks were his.** Passes 2 and 3 were
handed a byte-identical block; passes 4, 5 and 6 were handed a byte-identical
block three times running.

214's attribution is not at fault and the record should say so: those lines
render as the robot's own ("spoke first, unprompted" / "started a turn on
noticing someone"), **not** as Ryan. The model was never told he had spoken. It
was told, three times in nine minutes, that a conversation it had held with
itself had just ended.

### 1.7 Nothing persists the false-to-true flip — an absence with its denominator

- `state` is the only table of its kind (`sqlite_master` for `%state%` or
  `%hist%` returns one row). `state.social.scene` is **one** row, writer
  `brain.social.scene`, rewritten about every second. It answers what the scene
  is now and never how long it has been that way.
- No ledger row carries the reading: `json_extract(json,
  '$.conversation.since_last_turn_end_s') IS NOT NULL` returns 0 rows in the
  window, and the wider `json LIKE '%since_last_turn_end_s%'` also returns 0 —
  **against a control of 23,583 ledger rows in the same window at 20:5xZ, and
  30,072 at the 21:13Z re-derivation** (the table is live and grows; both
  readings return 0 for the field and 6 for `json LIKE '%conversation%'`, and
  those 6 are exactly the pass rows). The query is not structurally blind; the
  field is genuinely unpersisted.
- `inner_life.run`, the 60 s arming tick (`:915-948`), writes no ledger row by
  design — its own docstring says it "makes no model call, writes no ledger row
  and asks no door".

So the turns and the pass rows are the explicit proxy for the transitions, and
that is what 1.5 uses. One consequence the brief carries into step 2: **the pass
instant is not the arming instant.** `register_jobs` (`:1178-1199`) registers
the arming tick at `POLL_S = 60`; the pass is `InnerLife.mull`, whose single
production caller is `brain/src/brain/social/perform.py:332`, the social gate
affording a decided mull. The arm-to-pass delay is unbounded and unrecorded.

### 1.8 The cursor now, and two side findings in it

```sql
SELECT key, writer, updated_at, json FROM state WHERE key='mind.inner_life';
```

Writer `mind.inner_life`; state key `STATE = "mind.inner_life"`
(`inner_life.py:59`). The three field names the request used are correct
(`levels`, `armed`, `seen`, written at `:365-367`). The row is a state row with
one copy, so it is quoted here at **both** read instants rather than as a
standing value:

| read | `updated_at` | `levels.ended` | `armed` | `seen.ended_ts` |
|---|---|---|---|---|
| 20:5xZ | 2026-10-17T20:23:46.467Z (pass 6's own instant) | true | `scene_change` only; `conversation_ended` **absent**, spent by pass 6 | 2026-10-15T15:38:58.469Z |
| 21:13Z | 2026-10-17T21:06:45.642Z | true | `scene_change`, **plus `conversation_ended` armed at 21:06:44.851Z** | 2026-10-15T15:38:58.469Z (unmoved) |

**The seventh arming, and the one honest conversation in the set.** Between the
two readings the ended trigger armed again, and **no pass has spent it**: a
query for inner-life rows after 20:24:00Z returns **0 rows** at 21:13Z. The only
`role='user'` candidate before that arming is **his own voice turn at
21:05:34.971Z** (42 characters, inside the 21:05:30.352Z-to-21:05:35.513Z
unmute), so unlike the six this arming is consistent with a real exchange. The
same inference caveat as 1.5 applies — nothing records the edge — and it does
not change the six. Two things it does do: it shows the mechanism arms correctly
when he actually speaks, which is the behaviour step 1 must preserve rather than
suppress; and it is **a live demonstration of 1.7's unrecorded arm-to-pass
delay**, armed for over six minutes at the time of writing with the pass still
pending.

1. **`armed` holds a `scene_change` entry that nothing can ever spend.**
   `scene_change` is not in `TRIGGERS` (`:150`), and `personality.md`'s knob
   table says why: the inner life has three triggers, "four until 189 disabled
   `scene_change` under RYAN-DECISIONS 75, 2026-10-15". The entry is consistent
   with being residue armed before that disable — the date is suggestive and the
   causation is **not** measured here — and either way it is an armed entry with
   no consumer, which is the inert-guard shape.
2. **`seen.ended_ts` is two days stale** (2026-10-15T15:38:58Z) while six ended
   passes ran tonight, so whatever that field is for, the ended path is not
   keeping it current.

Both are reported as findings for the planning session, not fixed here.

### 1.9 Not measured, with the reason

1. **Which of the four clauses produced the FALSE half of each edge.** A new
   turn resets the window, but `runs_in_flight > 0` (pass 4's own run was open
   49.6 s) and `speaking` while a reply plays do the same, and all three are
   robot-caused. Nothing persists the clause values (1.7), so the headline holds
   on any of them but the exact lever per pass is unknown. This is what step 2's
   arming row is for.
2. **The arm-to-pass delay per pass.** The arming tick writes no row; only the
   pass instant exists.
3. **Whether the 19:26:42.666Z brain restart contributed to pass 3's edge.** It
   falls between passes 2 and 3, alongside the 19:26:39Z to 19:39:12Z perception
   outage recorded in results 218 section 6.4, and it is not separable from the
   wake-turn explanation with the records that exist.

A fourth, smaller one: **which cluster of three Ryan saw.** His message is
timed about 20:1xZ, and both passes 1 to 3 and the tighter 19:39/20:15/20:17
sequence qualify. Both are three ended passes with none of his turns in them, so
the finding does not turn on it.

### 1.10 What this section asked of brief 220, and where it went

Three asks went to the planning session at 21:10Z and all three are in the brief
on origin at `99a501b8`: the **session filter beside the source filter** (step 1,
because the source filter alone leaves the `reachy-iv` self-feed in place); **an
arming row carrying the four clause values** (step 2a, so the next such question
is one query rather than a reconstruction from stamps); and **a pass declined
when none of the block's turns are his** (step 2b, a second brake that holds even
if a future reader of the scene regresses).

**No audit row moved with this section.** It is a reading, not a landing: it
changes no code and publishes no behaviour. `personality.md`'s audit rows 2.3
(the social scene and its openings) and 4.1 (the inner life and its triggers)
are the rows brief 220 moves, and they move on gx10-2's landing, in the same
push as the code, with the planning session writing 2.3's prose line at that
point. The measurement above is what those rows will be said to have repaired.
