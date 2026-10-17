# Results 220: a conversation is an exchange with a person, not the robot's own row

Brief: `docs/tasks/220-a-conversation-is-an-exchange-with-a-person-not-the-robots-own-row.md`
(origin `99a501b8`). Box: **gx10-2** owns the code and the rest of this file.
**This first section is gx10-1's**, written under 148's rule that a box owning
one half of a task appends its own section, and it is the live reading the brief
asks for. Third person throughout.

Sections 2 onward are gx10-2's: the code, its tests, and the reverse-apply.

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

> **WITHDRAWN 2026-10-17T22:2xZ — see section 5.** The paragraph below is wrong
> about the SQL: `NULL IN ('voice','web')` evaluates to NULL, not false, so the
> source filter alone DOES refuse the inner life's `source IS NULL` wake turn.
> gx10-2 found it with a reverse-apply arm (`bench/220/reverse_apply.py` arm 1b)
> that stayed green against a test written to assert the opposite; this box
> verified it independently against `sqlite3` directly and against
> `store.query`'s own docstring ("a scalar means `=`; a list means `IN`",
> `brain/src/brain/store/store.py:361-362`). **The claim was true of what NULL
> MEANS and false of what the SQL does.** The derivation, the self-feed that
> really does survive step 1 (the run count, which has no source to filter on),
> and this box's own measurement of it — all six passes' `runs` rows, and pass 4
> as the one instance the stamps can attribute — live in **section 5**, written
> by the box that owns that code. They are deliberately not repeated here: one
> claim, one place to read it.

~~This is why the source filter alone is not the fix. The robot's remark and its
greeting are caught by `source IN HIS_TURN_SOURCES`; the inner life's own wake
turn is `source IS NULL` and would still be read, so the session filter is the
half that stops the faculty feeding itself.~~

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
on origin at `99a501b8`: the **session filter beside the source filter** (step 1
— **the stated reason was wrong and section 5 settles it**: the source filter
alone already refuses the wake turn, so on the quiet clause the session filter is
defence, untested by production, and the self-feed it was asked for is section
4's run count instead); **an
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

---

## 2. Step 0: every consumer of the scene's reading, and every unfiltered `role='user'` query (gx10-2)

Read in the tree at origin `99a501b8`, each consumer to the end of its function
rather than to the end of its line — brief 218's lesson, which cost a premise
about three blind readers that were one.

### 2.1 What reads `since_last_turn_end_s`, `conversation.ended` and `conversation.state`

| reader | `file:line` | reads | what changes when the robot's own rows stop counting |
|---|---|---|---|
| the verdict itself | `social/scene.py:192-194` | `since_last_turn_end_s` | the only window in the conjunction. It now measures HIS quiet, so a robot utterance neither opens nor closes the window |
| the published row | `social/scene.py:380-381` | `since_last_turn_end_s` | the number on `state.social.scene` becomes his quiet; every reader below inherits that |
| the change test | `social/scene.py:907-909` | `since_last_turn_end_s`, rounded to whole seconds | it moves once a second either way; unchanged in kind, and the scene still writes on change and not per tick |
| the inner life's trigger | `mind_loop/inner_life.py:477` → `arm` `:370-375` | `conversation.ended` | **the subject of this task.** The false-to-true edge no longer fires on the robot's own rows |
| the inner life's end instant | `mind_loop/inner_life.py:1135` (`_ended_at`) | `since_last_turn_end_s` | the 214 block's anchor becomes HIS last turn's instant rather than the newest row of anybody's. A robot utterance after his last turn no longer drags the anchor forward, so the span it renders is the conversation he was in |
| D1's worth state | `social/decide.py:468` → `worth_state(since_turn_s=...)` | `since_last_turn_end_s` | the engine is told how long since the PERSON spoke, which is the question the state's own sentence asks |
| D2's interpretation brief | `social/l4.py:301-302` | `conversation.state`, `conversation.ended` | `state` is unchanged (see below); `conversation_ended` becomes true of a conversation that happened |
| `scene.in_conversation` | `social/scene.py:426` | `conversation.state` | **unchanged.** `state` is built from `speaking` / `runs_in_flight` / `onset_busy` only (`scene.py:368-373`) and never from the window |
| `MomentTask.tick` | `social/moment.py:1964-1965` | `conversation.state` | unchanged, same reason |
| the emotion tap | `app.py:1963-1975` → `scene.in_conversation` | `conversation.state` | unchanged, same reason |
| `moment._answer_openings` | `social/moment.py:2770`, `:2847-2850` | `conversation.state` | unchanged, same reason |
| the gaze relay's note | `body/gaze_relay.py:1523` (comment) | `conversation.state` | unchanged, same reason |
| the nightly's fold | `scheduler/nightly.py:545` | a detail dict's own `ended`, NOT the scene's | not a consumer; named here because a grep for `"ended"` finds it |

**So the blast radius is narrower than the grep suggests**: four readers of the
WINDOW change meaning, and every reader of `conversation.state` is untouched,
because `state` was never built from the window. That was worth establishing
before the change rather than after: a reader who stopped at the grep would
have had the moment, the emotion tap and the answer path in the span.

### 2.2 Every `turns` read on `role='user'`, classified

The population is `brain/` and `mind/`, from `grep` for `query("turns"` and for
`FROM turns` together — one form finds the store's API and the other the three
raw-SQL readers, and neither finds both.

| site | means | in scope | what was done |
|---|---|---|---|
| `social/scene.py:735` | **HIS turn** — it defines what a conversation IS for the social layer | yes | step 1: role, source and session |
| `social/decide.py:573` | **HIS turn** — its answer becomes "What the person then said: …" in front of the decision engine | yes | step 3: role, source, and the session it already had |
| `mind_loop/residents.py:175` | ANY turn: a first-sight WATERMARK, not a claim about whose turn it is | no | left, with the reason in a comment at the site and an arm that drives the case that would differ |
| `mind_loop/residents.py:181-198` | HIS turn | already correct | 185 step 2 moved it to `HIS_TURN_SOURCES`; untouched |
| `mind_loop/inner_life.py:508` (`since_his_turn_s`) | HIS turn | already correct | uses `HIS_TURN_SOURCES`; untouched |
| `tools/quiet_gate.py:908-959` | HIS turn | already correct | `RYAN_SOURCES`, the authority; untouched |

Three readers with no `role` filter at all were read and are **not** this
task's class, each named here so the next census does not re-chase them:
`app.py:4564` and `console/events.py:525` take the newest row of any kind
behind a store write-hook and branch on `role == "assistant"`; `deliver.py:794`
(`conversation_rows`, after this task) walks the span of every role on purpose,
because the robot's own turns are part of the exchange it renders.

**One reader with no role filter is a question and not a finding**, routed to
the planning session rather than changed here: `mind/drives.py:456`
(`read_last_exchange_ts`) takes the newest `turns` row of ANY role and ANY
source as "the last exchange", and it anchors the restless ramp. The robot
talking to itself writes two rows, so its own remark currently resets the need
that pays for its own mulling. That is the same family as this task and a
different decision — whether an assistant row counts at all is not something
`HIS_TURN_SOURCES` answers — so it is named with its query and left.

---

## 3. Step 1: the scene's last turn is his, and in this conversation

`SceneTask._since_last_turn_end` now reads

```python
found = self._store.query(
    "turns",
    where={"session_id": self._session_id,
           "role": TURN_ROLE_HIS,
           "source": list(HIS_TURN_SOURCES)},
    order="id desc", limit=1)
```

**ONE READ, NOT TWO, and that was the worker's choice to make.** `Store.query`'s
`where` takes a list as `IN` (`store/store.py:361-363`), so the pair reaches
SQLite as `source IN (?,?)` beside the role and the session and the newest
matching row comes back in one statement. The alternative the brief allowed —
a read per source and a max in Python — would be two statements answering one
question, and the `IN` form is the shape `tools/quiet_gate.py` already uses for
the same population.

`rows.SCENE_SESSION = "reachy"` is new and is the session the scene is about,
declared once and taken by **both** of the task's session-scoped clauses, with
`SceneTask(session_id=...)` as a parameter so a test can drive the
"another session is busy" case. `conversation_ended`'s docstring and
`rows.py`'s `ENDED_QUIET_S` comment now say what a conversation is.

---

## 4. The second self-feed, through the clause step 1 does not touch

**Found by reading the clause the fix had not changed**, after gx10-1's section
1.9 recorded "which of the four clauses produced the FALSE half of each edge"
as unmeasurable.

`conversation_ended`'s first clause is "no non-terminal run", and `scene.py`'s
own docstring says "no non-terminal run **on `reachy`**" (`:490-497`). The
implementation did not: `console/api._runs_in_flight` counted every session.
So the inner life's own pass, which is a run in `reachy-iv`, made that clause
non-zero while it ran and zero when it finished — and with the quiet clause
permanently satisfied after step 1 (his last turn hours old), **that transition
is a complete false-to-true edge by itself**. The faculty would have gone on
arming itself after step 1, through a different clause.

`_runs_in_flight` gains an optional `session_id`; `None` keeps the console's
own meaning, which is every session, and the scene passes `SCENE_SESSION`.
The narrowing goes in the OUTER `WHERE` and not in the `MAX(id)` subquery,
which is bounded per `run_id`, so a run whose rows span the window bound still
resolves to its true latest state.

This is a mechanism, not a measurement of the six passes: nothing persists
which clause flipped, which is exactly what section 6 below repairs.

---

## 5. A correction to the amendment's premise: the source filter already refuses the wake turn

The amendment of 21:10Z says "the source filter alone leaves the self-feed",
reasoning that the inner life's wake turn is `source IS NULL` and NULL is also
a person on an unrecognised channel. **That is true of what NULL MEANS and
false of what the SQL does.** `source IN ('voice','web')` evaluates to NULL for
a NULL source, which is not true, so the row is already excluded by the source
filter.

**It was found by the instrument and not by argument.** `bench/220/reverse_apply.py`
arm 1b restores the session-less `where` and was reported **STILL GREEN** on
its first run, against a test written to claim the opposite. The arm is now
pointed at what the session filter really does refuse — a `voice` or `web` turn
in another session — and reproduces; the correction itself is pinned by
`test_THE_SOURCE_FILTER_ALONE_ALREADY_REFUSES_THE_WAKE_TURN`, which asserts the
`IN` predicate against the store's own SQL rather than through the reader's
phrasing.

Two consequences, and the second is the one that matters:

1. The session filter on the QUIET clause is **defence and not the live
   repair**. Nothing in production writes a `voice` or `web` turn outside
   `reachy` today, so it is right for a reason that is not yet exercised; it
   stays, because a reader that is right for the wrong reason stops being right
   when the reason changes, and it is recorded as untested-by-production.
2. **The self-feed the session concept really catches is section 4's**, in the
   run count, where there is no source to filter on at all.

**AND THE FIRST VERSION OF THIS SECTION THEN OVERSTATED IT, with an argument
that does not hold.** It read: "passes 3 to 6 most likely came through clause 1
and not clause 4 — which also fits the stamps better than the wake turn does:
gx10-1 measured the wake turn written 3 ms after each pass, while the edge
needs 25 s of quiet AFTER the flip, and a run that is non-terminal for the
length of a pass and terminal at its end produces the flip at the END of the
pass." gx10-1 refuted the timing half from the live rows within the hour and
this box accepts the refutation: **the run's FINAL arrives 2 to 3 s into a
pass, long before the 25 s quiet bound, so in five of six the quiet clause
bound LATER and the stamps cannot tell the two mechanisms apart at all.**

What the rows do establish (gx10-1's measurement, on the live store, quoted
with its provenance and not re-derived here):

- **the clause was genuinely exercised, not merely available**: all six passes
  wrote `runs` rows PENDING → STREAMING → FINAL with `session_id='reachy-iv'`,
  18 rows for the six, and `console/api.py:2419-2431` bounds only on `ts` and
  latest-state-per-run, so every one of them counted;
- **pass 4 is a measured instance of the clause-1 mechanism and the other five
  are not attributable**: its run took 49.6 s, outlasting the quiet bound by
  24.5 s, so its earliest possible `ended=true` (20:16:07.335Z) is the RUN
  going terminal and nothing else. One of six, which is one more than this box
  had.

| pass | wake + 25 s | run FINAL | earliest `ended=true` | gated by |
|---|---|---|---|---|
| 1 | 18:59:07.720 | 18:58:44.908 | 18:59:07.720 | the quiet clause |
| 2 | 19:23:31.351 | 19:23:09.277 | 19:23:31.351 | the quiet clause |
| 3 | 19:39:39.518 | 19:39:17.436 | 19:39:39.518 | the quiet clause |
| 4 | 20:15:42.825 | **20:16:07.335** | **20:16:07.335** | **the run going terminal** |
| 5 | 20:17:56.853 | 20:17:33.609 | 20:17:56.853 | the quiet clause |
| 6 | 20:24:11.473 | 20:23:48.331 | 20:24:11.473 | the quiet clause |

Both columns are **bounds and not instants**: `speaking` and `onset_busy` can
hold `ended` false past either and neither is persisted, so the table gives the
earliest possible true and the real edge is at or after it. That is the same
gap section 6's arming row closes, now stated from the other side.

**So the honest reading is narrower than the one this box sent and wider than
the one the amendment carried.** Both self-feeds were live; the quiet clause
gated five of six on stamps and the run clause provably gated the sixth; and
the source filter alone would have stopped the first five while leaving the
sixth, which is why both fixes are in this landing and neither is ceremony.

A note on how the exchange went, because the method is the transferable part:
this box corrected gx10-1's premise from a reverse-apply arm, gx10-1 verified
it against the SQL directly and then refuted this box's own supporting
argument from the live rows, and each side adopted the other's wording rather
than defending its own. Two inferences met and produced one measurement
(pass 4) that neither had. The thing that made it possible is that both claims
named what they were — inference from mechanism, inference from the only
candidate row — instead of arriving as findings.

A second fixture fault was caught by the same arm. The first cut of the wake-turn
test wrote both rows in the same millisecond, so the pre-fix reader and the
fixed one returned the same number and the arm passed on a reader that filtered
nothing — arm 1 restored `where={"role": "user"}` and the test stayed green.
`age_row` now moves the store's own stamp back after the write (the column
refuses a caller's value, correctly), and both arms discriminate.

---

## 6. Step 2a: the arming leaves a row behind

`inner_life.run`'s docstring said "writes no ledger row", and that was a cost:
gx10-1 bounded six passes to the second and still could not say which clause
produced the FALSE half of each edge, or how long an arming waited for a pass.
`social.scene` is a state row rewritten every tick, so the values the
conjunction was built from are gone the moment they change.

`ended_arming_row` is pure and carries the four clause values plus
`since_his_turn_s` and the scene's own `ts`:

```
event  mind.inner_life.armed      (its own name, never a `kind` on the pass row)
trigger conversation_ended
runs_in_flight / speaking / onset_busy / since_last_turn_end_s / since_his_turn_s / scene_ts
```

- **Its own event name**, for 197's reason: `_cap_cleared` once filed an
  episode's end under the quiet trigger's name and every count of that trigger
  was wrong for 33 rows. A census of passes must not have to subtract armings.
- **ARRIVING, not moved**: no row before this publish carries the name, so a
  window spanning the restart branches on key PRESENCE and never on 0.
- **At the EDGE, read from the cursor's armed key either side** — not from
  `arm`'s `changed`, which is true for any change at all (a briefing stamp
  moving would otherwise file an arming), and not from the level, which would
  be a row a minute all night.
- **After the cursor is persisted**: a row is a record of an arming that
  happened, and an arming that failed to persist did not happen.
- **No word of anybody's.** `since_last_turn_end_s` is a duration, not a stamp
  of his and not a quotation; the arm asserts every string on the row is one of
  `event`, `trigger` or `scene_ts`.
- Every clause key is present even when the scene row did not carry it, as
  `None` — a key added only when it applies collapses two causes into one blank
  (`gaze_policy.py:307-322`).

`run()` and `mull()` both write it, through one helper, so the arming that
happens inside a spend is recorded like any other.

---

## 7. Step 2b: a conversation with none of his turns is not one

gx10-1 measured 214's block handed to all six passes, two turns each, **0 of 12
his**, byte-identical across passes 2 and 3 and across 4, 5 and 6 — the model
told three times in nine minutes that a conversation it had held with itself
had just ended.

`InnerLife.mull` now refuses an ended pass whose span holds no turn of his:

- the span is **`deliver.conversation_rows`**, extracted out of
  `conversation_lines` so the brake and the block read ONE walk with one anchor
  and one gap. Two walks over one span would be the two-spellings fault on the
  bound this whole task is about.
- the predicate is **`deliver.is_his_turn`**, new and deliberately NOT
  `attribute_turn`'s "Ryan": that function answers "whose words are these, for
  a model reading them" and its `else` labels every unrecognised `role='user'`
  row as his on purpose, which is how the 442 historical internal rows render.
  This asks the narrower question and there NULL is not his.
- **the arming is SPENT.** Left armed, the same empty exchange would be offered
  at every tick for ever, and the event it stands for has been looked at and
  found to be nothing.
- **nothing is discharged**: no model call was made, so there is nothing to
  discharge the need with — 202 step 3's distinction, applied to a refusal that
  is not the engine's.
- **the reason is COUNTED on the pass row** (`declined: "no_turn_of_his"`), a
  word and not a sentence so a census groups. A refusal whose only symptom is
  an absence is the fail-open class this repo has paid for five times.
- **it fails OPEN, on two inputs.** An unreadable store answers "yes, his turn
  is there" and the pass proceeds — the permissive direction, matching
  `since_his_turn_s`'s own choice; and an EMPTY span is not a refusal either,
  because `conversation_lines` already renders nothing for it and the pass gets
  `FRAME` alone. The refusal is for a span that HAS turns and none of them his,
  which is the case measured.

It is the LAST brake and not the first: step 1's filters stop the edge being
armed at all, and this catches a pass that reaches here anyway because the
span is the conversation's own shape and can hold the robot's rows alone for
reasons the scene cannot see.

The control arm is the one gx10-1 asked for: the seventh arming of the evening
came from his own 21:05:34.971Z voice turn and was still unspent at 21:13Z, so
the brake must leave that path working. `test_AN_ENDED_PASS_OVER_A_REAL_EXCHANGE_IS_NOT_DECLINED`
drives it to the engine.

---

## 8. Step 3: the response window, and the reader left alone

`decide.first_utterance_in_window` is the one read in the tree whose answer
becomes the sentence "What the person then said: …" in front of the decision
engine. It filtered `session_id` and `role` and not `source`, so an autonomous
utterance inside the act's response window came back as the person engaging
with what the robot said — the robot's own directive quoted to it as somebody's
answer.

Two arms, and the second is the reason the filter belongs in SQL rather than in
a loop over the result: `RESPONSE_TURN_LOOKBACK` is 20 rows NEWEST FIRST, so
twenty autonomous utterances after his reply would have filled the bound and
pushed his words out of the window entirely — a blank that reads as "he said
nothing", with a denominator of 20 saying the read was fine.

`residents.mine_utterances`'s first-sight seed (`residents.py:175`) is the one
`role='user'` read left unfiltered, and it is **driven rather than argued**:
`test_THE_RESIDENTS_SEED_IS_A_WATERMARK_AND_IS_LEFT_UNFILTERED` builds the case
that would differ — a robot row NEWER than his last — and asserts the mined set
is identical either way. Filtering it would move the seed back to his newest
row and the rows between would then be read once and dropped by the loop's own
filter at `:198`. The reason is now a comment at the site, because the two
readers beside it had the fault and the next reader will ask.

---

## 9. Step 2's recording: the robot's own rows inside the 214 block

**Not built; recorded for the planning session, which is what the brief asks.**

They are there, and correctly attributed. `conversation_rows` walks every role,
and `attribute_turn` maps each robot source through `ROBOT_GROUNDING`
(`deliver.py:147-154`): a remark renders as `you (spoke first, unprompted)`
with its directive replaced by `(chose to say something unprompted)`, a
presence turn as `you (started a turn on noticing someone)` keeping `wake.text`,
and the two proposer turns under their own phrases with their directives
replaced.

**The reading from this box: inside a real exchange they belong there**, and
the table's own comment is the argument — "spoke first, unprompted" is true of
a remark and false of a presence wake, so the four are distinguishable and the
model is being told something true about its own part in the conversation.
What was wrong was never the attribution; it was that the block had no turn of
his in it at all, which sections 3 and 7 are. After this task an ended pass
either holds one of his turns or does not happen.

Two things the planning session may want to rule on, neither changed here:

1. The block's SPAN is bounded by `CONVERSATION_GAP_S` over consecutive turns
   of any kind, so the robot's own utterances **extend** the span as well as
   appearing in it. An autonomous remark 4 minutes after his last turn keeps
   the exchange "open" for the block's purposes while the scene, after this
   task, calls it ended. The two bounds now disagree deliberately and nobody
   has ruled which is wanted.
2. A span whose only turns are the robot's still renders a block for a QUIET
   pass (nothing refuses it there), which is a smaller version of the same
   question and is out of 220's scope as written.

---

## 10. The tests and the reverse-apply

`tests/rules/test_a_conversation_is_an_exchange_with_a_person.py`, **24 arms**.
Every `turns` row is written by `RunEngine._persist_user_turn` from a turn built
by its own production builder (`submit.remark_turn`, `presence.turn_for`,
`InnerLife.turn`, a voice `Turn`), with the REAL `Run` dataclass, so the
`source` column under test is decided by `engine._turn_source` and never by this
file. Every `wall` is derived from a stamp read back out of the table, so the
fixture and its subject share a clock domain.

Three faults in this file's own instruments, each caught here and each recorded
because the file is otherwise green either way:

- **a fresh `SceneTask` per tick reads the previous one's row.** `__init__`
  calls `_load()`, so the second task took up the first's scene and `tick()`
  answered None for "unchanged" — a scene that was written reading exactly like
  a scene that was not. One task is built and its wall clock moved under it.
- **two rows written in the same millisecond cannot discriminate a reader that
  picks the newest matching row** (section 5).
- **the run's `session_id` was hardcoded** while the turn carried its own, so a
  turn built for another session landed in `reachy` anyway and the arm that
  needed it could not have failed. Caught by that arm's own assertion on the
  sessions actually written.

`bench/220/reverse_apply.py`, the **fifth copy** of that harness's shape
(152/164, 189, 192, 202, this): **6 arms, 6 reproduced, 0 still green**, every
arm restored bytes-equal with its `git diff` identical to before. 202's header
already said the signal is that it should be `tools/reverse_apply.py` with the
arms as data; brief 199 is that task and it is still in this box's queue behind
209. Widening 220's span to build it was refused.

| arm | restored | reproduces |
|---|---|---|
| 0 | `scene.py` + `decide.py` whole, pre-220 | 6 of 12 nodes |
| 3 | `inner_life.py` + `deliver.py` whole, pre-220 | 4 of 5 brake nodes |
| 1 | the scene's `where` → `{"role": "user"}` | 4 nodes |
| 1b | the scene's `where` without the session | the other-session node |
| 1c | the run count over every session | the second self-feed |
| 2 | the response window's `where` → role only | both step-3 nodes |

### 10.1 What the whole-tree run found that every targeted run had missed

The files 220 touches were green throughout. `make test` over the tree was
**3 failed, 9,250 passed, 14 skipped** on the first run, in three files this
task never opened, and all three are worth recording.

**`tests/contract/test_console_mind_views.py::test_is_pass_is_a_positive_predicate_over_every_row_shape_task_191`
is the gate working exactly as its own docstring promises**, and it is the
find of this landing. It walks `inner_life.py` by AST for every call whose
name ends `_row`, and printed the two new ones with their lines and keyword
sets: `(1118, ['declined','discharged','now'])` and `(1311, ['now'])`. Both
are now named with what `_is_pass` does with them, and both are refused:

- the **decline** row is the dangerous shape 197's blocked row was — a real
  `trigger` and the empty `effects` dict `_row` seeds on every row, so it
  would draw "inner life, conversation ended: no effects" if it reached the
  line. `run_id` is the only thing separating it from a legitimate pass that
  thought nothing, which is why `_is_pass` is positive;
- the **arming** row is out of that view's reach twice over
  (`_inner_life_rows_sql` filters `$.event = LEDGER_EVENT` AND
  `$.run_id IN (...)`, and it has neither), and is enumerated anyway rather
  than excluded, because an exception list is how the next shape gets in.
  Its arm builds it with `ended_arming_row` rather than describing it.

The same test's `run()` guard had to be **narrowed and not dropped**: it
asserted the string `_row` is absent from `run`'s source, meaning "the row
rate is not a function of `POLL_S`". `run()` now writes one row, at an edge,
and the volume argument survives — edges are bounded by conversations ending.
So it asserts what was always meant (`self._row(` and `self._pass(` absent,
`_note_arming(` present) and points at the arm that bounds the arming's rate.

**The other two were FIXTURES claiming to be writers.**
`test_social_decide_response.py`'s `_said` and
`test_decision_off_the_loop.py::_one_pending_act` both write a `turns` row and
both say in their own text that it is written "as the turn writer writes one"
— and neither wrote `source`, which the writer sets from the trigger. So
fourteen arms and two arms went red for the fixture's reason and not the
code's. `_one_pending_act`'s is the sharper of the two: its docstring already
warns that without a turn in the window the decider "never reaches the client
and returns the live verdict on its documented `no_utterance` path — which is
how the first version of this test *passed* tick one", and a sourceless row
is now exactly that case. Both carry `HIS_TURN_SOURCES[0]`, read and not typed.

And `test_inner_life.py::test_THE_120_S_DOOR_IS_GONE_AND_THE_DAMPER_HAS_IT`
asserts `run()`'s whole return dict rather than a `.get`, so it went red on the
new `armed_row` key — which is the assertion shape working, and the key is now
asserted true there.

---

## 11. The receipt

**gates220, LIGHT, GREEN.** `tools/arm_watcher.sh --task 220 --unit gates220
--ceiling 1800 --workdir /home/ryan/repos/Hexapod --
/home/ryan/repos/Hexapod/tools/four_gates.sh
/home/ryan/bench-archive/220/gates220`, armed 2026-10-17T21:44:54Z, closed
21:54:14Z (9 min 20 s). `bench/220/gates220-receipt.txt` is the receipt
verbatim.

```
mode: LIGHT
reason: no perception path, no replay-marked test, no shared test
        infrastructure, and nothing collected only by test-overlay
span:  15 path(s) (origin/main..HEAD)
HEAD   c134fef38f007381ffad7eccd4a6a391cee0afe8
TREE   aea45dcf9ea5dbe54f1aef1828e5c1dbf46593ee
dirty-lines-before 0 ... dirty-lines-after 0
GATE lint exit 0   21:44:56Z -> 21:45:00Z   anchored-FAILED 0  anchored-ERROR 0
GATE test exit 0   21:45:00Z -> 21:54:13Z   anchored-FAILED 0  anchored-ERROR 0
  9253 passed, 14 skipped, 13 deselected, 1 xfailed in 549.20s
RECEIPT end sum-of-exits 0 over 2 gates: lint 0 test 0
```

**THE COUNT TRAVELS AS PASSED PLUS SKIPPED WITH THE SKIP SET NAMED**: 9,253 +
14 = **9,267**, and the receipt prints why each skip is one. The 13 deselected
are the live set PLUS the replay-marked tests on the FIRST invocation, which is
the receipt's own distinction and not this file's. Thirty-four tests in
`tests/rules/test_perception_sev.py` are UNCOLLECTED here (its column-0
`importorskip("cv2")`, which the workspace venv deliberately cannot satisfy)
and are out of a LIGHT receipt's scope by construction — stated, because a
green that covers none of them looks exactly like one that does.

**No engine stopped and no outage was declared**, which is what LIGHT buys:
`grid: NOT CONSULTED` is honest here rather than a gap, since this receipt
makes no claim about the brain's job grid and took no window.

**The census read `foreign=0` at every bracket, and the zero is a reading
rather than arithmetic**: `MIDGATE PASS test: own-cgroup=2 on attempt 2 of 20`
— the tracked matcher SAW this receipt's own two pytest processes
(`uv run pytest` and the inner `.venv/bin/python .../pytest`, which is the
shape that outlives a killed wrapper), so the surrounding zeros are a quiet box
and not a blind matcher. That is 161's repair working in production.

**NVRM**: 0 in the window, against 1,762 kernel lines since boot by the SAME
`--since` form, so the bound works and the window really was quiet. 1 NVRM line
this boot, none in the prior hour.

**One thing the receipt does NOT carry, and it is this box's to say**: the
`arm_watcher` log holds three lines (START, ARGV, DONE), because `four_gates.sh`
writes its gates into its output directory and not to stdout. So the terminal
line proves the unit lived and died cleanly and the VERDICT is in
`receipt.txt`; a reader who went to the watcher's log for the counts would find
none. The two are consistent here (`exit=0` beside `sum-of-exits 0`) and are
one instrument with two spellings, not two witnesses — CLAUDE.md's own
correction on that pair, which is why the anchored-FAILED counts are quoted
beside both.

A pre-check `make test` on this tree an hour earlier found the three reds in
section 10.1 and was re-run after the repairs; **its verdict was NOT taken from
the harness's exit code**, which read 0 on the run that printed
`make: *** [Makefile:69: test] Error 1`. The receipt above is the first reading
of this tree that carries its own log.

---

## 12. Step 4: the two publish reads, named for gx10-1

gx10-1 takes the restart and runs these; this box names them. Both are
**bounded by the new child's own first row**, never by the second the restart
was ordered, because the first `tick_summary`-shaped row after a restart can be
the dying process's.

The span is this push's; the step line states `<previous restart's tree>..<this
one>` with its code-path count and names what went live from
`git diff --name-only` over it — 220 is a passenger in whichever publish gx10-1
takes next, and 214's block is already live since the 07:22:21Z restart.

**READ A — an autonomous utterance ends no conversation.** Take the first
`turns` row after the restart whose `source` is one of `social`, `presence`,
`iv_proposal`, `iv_proposal_deliver`, and over the next 300 s assert:

```sql
-- zero ended passes attributable to it
SELECT COUNT(*) FROM ledger
 WHERE source = 'route'
   AND json_extract(json,'$.event') = 'mind.inner_life'
   AND json_extract(json,'$.trigger') = 'conversation_ended'
   AND ts >= :utterance_ts AND ts < :utterance_ts_plus_300s;
-- AND zero armings, which is the sharper half and is new
SELECT COUNT(*) FROM ledger
 WHERE source = 'route'
   AND json_extract(json,'$.event') = 'mind.inner_life.armed'
   AND ts >= :utterance_ts AND ts < :utterance_ts_plus_300s;
```

both **0**, with `social.scene`'s `conversation.ended` read at two instants
inside the window and `true` at both. **The arming count is the instrument to
prefer**: a pass can be absent because the gate did not afford it, which looks
identical to the fix working, and the arming row cannot.

**AND ITS DENOMINATOR, or the zero is worthless**: the same two counts over an
equal-length window on the pre-restart tree, where gx10-1 measured six passes
in four hours. A zero on a box where the faculty is quiet for other reasons is
an exposure reading, not a measurement — 193 step 7's lesson, and 198's.

**READ B — his turn still arms it, exactly once.** The first `turns` row after
the restart with `role='user'` and `source IN ('voice','web')` in session
`reachy`, followed by 25 s of quiet, gives exactly **one** `mind.inner_life.armed`
row whose `since_last_turn_end_s` is between 25 and about 85 (`ENDED_QUIET_S`
plus the scene's and the faculty's poll periods), and whose `runs_in_flight`,
`speaking` and `onset_busy` are `0`, `false`, `false`. This is the path gx10-1
asked be left working: the seventh arming of 2026-10-17 came from his own
21:05:34.971Z turn, and a fix that suppressed the trigger rather than
correcting it would pass read A and fail here.

**READ C, cheap and worth taking at the same moment**, because section 4 is a
mechanism and nobody has yet seen it live: with an inner-life pass in flight,
`/health`'s social scene should now read `conversation.ended` **true** where it
previously read false. One read of `state.social.scene` while a
`runs` row in `reachy-iv` is non-terminal settles it.

The cursor findings gx10-1 recorded in its section 1.8 — an `armed.scene_change`
entry that is not in `TRIGGERS` and so can never be spent, and a two-day-stale
`seen.ended_ts` — are **not** touched by this landing and are still there after
it. They are named here so the publish read does not report them as new.

---

## 13. The audit rows

Both moved in this push, which is the rule.

- **2.3** (the social scene and openings): the status is unchanged and the note
  gains what the scene now means by "whether a conversation is over". The
  planning session writes 2.3's prose line at the landing; this box moves the
  row only.
- **4.1** (the inner life's mulling turn): the row gains the six passes, the
  two self-feeds and the two brakes, with the correction in section 5 stated
  as a correction.

---

## 14. Routed to the planning session, not built

1. **`mind/drives.py:456`'s `read_last_exchange_ts`** anchors the restless
   ramp on the newest `turns` row of any role and any source, so the robot
   talking to itself resets the need that pays for its own mulling. Same
   family, different decision (whether an assistant row counts is not a
   question `HIS_TURN_SOURCES` answers). Section 2.2 carries it with its site.
2. **The block's span and the scene's `ended` now disagree deliberately**
   (section 9): the robot's own utterances extend the 214 span while no longer
   extending the conversation. Which bound is wanted is a design call.
3. **`tools/reverse_apply.py` is owed** (brief 199): this is the fifth hand
   copy of that harness, and 202's own header said so three weeks ago.
4. **`scene.py:490-497`'s docstring was right and the code was not** for the
   run clause (section 4). The class is "a docstring that asserts a scope the
   line does not implement", which this file already records twice about
   lifetimes and once about no-writer comments; it is worth a line in CLAUDE.md
   in the planning session's words if they agree.
