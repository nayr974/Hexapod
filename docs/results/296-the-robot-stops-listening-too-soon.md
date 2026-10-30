# 296 results: the robot stops listening seconds after it finishes speaking

Serves `docs/architecture/personality.md` section 3 (the social mind: timing;
3.2 openness and the ENGAGED pattern).
no-row-moved: step 1 is a READ on gx10-1 and changed no code; 3.2's clauses are
unchanged by it. The fix is step 2 on gx10-2 and the row moves with that
landing.

Box: gx10-1, step 1. Author: gx10-1's subagent for brief 296, 2026-10-29.
Every figure below is **measured here** from
`sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'` and from
the live brain child, on gx10-1's own clock (`Etc/UTC`), unless marked
otherwise. Citations into `brain/` are by SYMBOL and carry no line number:
gx10-2 is editing this layer for step 2 and a line number would go stale.

## 0. The answer in one line

**The reply window expired WHILE THE ROBOT WAS STILL SPEAKING, and nothing can
re-open it afterwards.** His turn at 03:50:20.042Z was admitted and did not
move the window's base; the base in force was the END of the robot's PREVIOUS
reply (03:50:14.955Z), so `step_tick` closed the conversation `unanswered` at
03:50:45.891Z -- **11.189 s before the robot's own last audible frame**. His
reply 6.662 s after that frame was therefore judged against CLOSED and refused
`addressing:overheard`. **4 of 4** `unanswered` closes in the last day have
exactly this shape.

## 1. The rows of the exchange, after `roon_play_music` went in force 03:23:03Z

`turns`, his own channels (`source IN ('voice','web')`) and the refused channel
(`source='overheard'`), session `reachy`:

| id | ts | source | text (head) | run |
|---|---|---|---|---|
| 12153 | 03:50:08.472Z | voice | "hey robot" | r5763c9d2512c |
| 12154 | 03:50:12.265Z | (assistant) | "Hey. Eating at the desk again, huh." | r5763c9d2512c, `spoken_ms` 3650 |
| 12155 | 03:50:20.042Z | voice | "yeah can you try putting some music on in the office again" | r2807ffffddba |
| 12156 | 03:50:48.093Z | (assistant) | "On it." + the music result | r2807ffffddba, `spoken_ms` 23860 |
| **12157** | **03:51:03.742Z** | **overheard** | **"thank you. can you give me more details on that"** | **none** |
| 12158 | 03:51:11.378Z | voice | "robot can you give me more details on that" | r838902907cb9 |
| 12159 | 03:51:18.273Z | (assistant) | "It kept giving me albums when I asked for the record..." | r838902907cb9, `spoken_ms` 20110 |
| 12160 | 03:51:51.733Z | voice | "thank you. what do you mean by it kept offering me shuffle" | rf7ddc2306dc4 |

12157 is the turn his report is about: "it stopped listening to me until I
addressed it". 12158 is him addressing it -- the same sentence with `robot` in
front, which opened the conversation by `name` with `overheard: 1` on the row.

```
SELECT id, ts, role, source, speaker, text, spoken_ms, run_id FROM turns
 WHERE ts >= '2026-10-29T03:23:03Z' ORDER BY ts;
```

### 1.1 The robot's own audible end, from `body.speaker`, not from the turn row

`turns.spoken_ms` is PRODUCED audio. The room is `body.speaker`'s drained
report. The Pi's `clauses_played` is **ABSENT** from this window -- 0 rows
carry the key between 03:49Z and 03:53Z -- so it is reported absent and not as
a zero, and the robot's last audible frame below is `body.speaker`'s.

| run | drained row `ts` (brain receipt) | `frame_ts` (Pi) | `played_s` | `window_base` |
|---|---|---|---|---|
| r5763c9d2512c | 03:50:14.955Z | 03:50:14.811Z | 3.712 | **speaker** |
| r2807ffffddba | **03:50:57.080Z** | 03:50:56.976Z | 31.872 | **gateway** |
| r838902907cb9 | 03:51:34.518Z | 03:51:34.517Z | 20.096 | speaker |
| rf7ddc2306dc4 | 03:52:17.883Z | 03:52:17.883Z | 23.872 | gateway |

`window_base` is the word 260's amendment puts on the row. `speaker` means the
Pi's report MOVED the base to the room's end; `gateway` means it did not. The
music reply's row says **gateway**, and 2.2 below says why.

```
SELECT ts, json FROM ledger WHERE source='gateway'
 AND json_extract(json,'$.event')='body.speaker'
 AND ts >= '2026-10-29T03:49:00Z' AND ts <= '2026-10-29T03:52:30Z' ORDER BY ts;
```

### 1.2 The decision rows

`source='social'`, `$.event='social.addressing'`:

| ts | from -> to | reason | token | overheard |
|---|---|---|---|---|
| 03:50:08.470Z | closed -> open | `name` | robot | 0 |
| **03:50:45.891Z** | **open -> closed** | **`unanswered`** | null | 0 |
| 03:51:11.235Z | closed -> open | `name` | robot | 1 |
| 03:52:04.941Z | open -> closed | `unanswered` | null | 0 |

## 2. The decider's own reason, as the writer records it

Two rows, both verbatim from the store, neither inferred.

**(a) the close**, `social.addressing` at 03:50:45.891Z:

```json
{"event": "social.addressing", "ts": "2026-10-29T03:50:45.891Z",
 "from": "open", "to": "closed", "reason": "unanswered", "who": "speaker_1",
 "token": null, "chars": 0, "roster": null, "overheard": 0,
 "absent_for_s": null}
```

**(b) the refusal of his reply**, `source='gateway'`, `$.event='turn_null_run'`
at 03:51:03.742Z:

```json
{"event": "turn_null_run", "session_id": "reachy", "speaker": "speaker_1",
 "trigger": "voice", "via": "voice", "gate": "addressing:overheard",
 "reason": "not addressed to the robot; stored as overheard",
 "transcript_chars": 47, "transcript_words": 10, "turn_marks_id": 3503306,
 "trace": ["presence:present", "rest:awake", "floor:solo",
           "addressing:overheard"],
 "ms": 243.1, "n_present": 1, "n_present_fresh_s": 90.0,
 "n_present_fresh": true, "room_age_s": 0.81}
```

The paired `turn_dropped` row at the same instant reads
`"reason": "addressing:overheard", "phase_idle": true, "text_chars": 47`.

**The reason is `unanswered` and not `silence`, `decay` or `departure`**, and
that matters for step 2: presence was fine (`presence:present`, `n_present` 1,
`room_age_s` 0.81), the floor was fine (`floor:solo`), the roster was `fresh`.
Nothing about the room closed this conversation. **The robot's own clock did.**

### 2.1 Why the close fired while the robot was mid-sentence

The arithmetic, from the rows above:

* base in force at the close = **03:50:14.955Z**, the drained end of the
  PREVIOUS reply (its row says `window_base: speaker`, so the base had been
  moved to the room's own end).
* his turn 12155 at 03:50:20.042Z was **5.087 s** inside the window and was
  admitted (`step_voice` on an OPEN state returns `why=open` and re-stamps
  NOTHING; `step_speech_ended`'s own docstring says so: "the voice reply path,
  which stamps nothing at all today").
* close at 03:50:45.891Z = base **+ 30.936 s**, i.e. the first tick past
  `REPLY_WINDOW_S`.
* the robot's answer TO 12155 was still playing: it ran 03:50:25.104Z to
  03:50:57.080Z (31.872 s). **The close preceded the robot's own last audible
  frame by 11.189 s.**
* his reply 12157 arrived **6.662 s** after that frame (6.766 s after the Pi's
  `frame_ts`) -- "seconds after it finished speaking", exactly as he reported.

### 2.2 And nothing could re-open it, by construction

`step_speech_ended` and `step_speaker_drained` in
`brain/src/brain/social/addressing.py` are both **no-ops on CLOSED** -- read in
their source and then DRIVEN (section 4): the gateway's drain at ~03:50:55Z and
the Pi's report at 03:50:57.080Z each found the state already closed, which is
why that row carries `window_base: gateway` rather than `speaker`. The end of
the robot's own 31.9 s sentence never became a base.

So the brief's three candidate causes resolve as: **not** a clock started at
speech START (260 fixed that, and 1.1's `speaker` base on the first reply
proves the fix is live); **not** the music action ending the exchange (no
`dismissal`, no tool-related reason on any row); but **the window measured from
the END OF THE PREVIOUS reply, running out during THIS one.**

### 2.3 The `addressed` shadow (255) disagreed with the live gate on that turn

`source='social'`, `$.event='social.decision'`, `$.kind='addressed'`, five rows
in the exchange. On the refused turn at 03:51:03.617Z the shadow chose
**`robot`** at p=0.727 while `live_answer` was **`not_robot`** -- 1 disagreement
of 5. It changed nothing (`consumed: false`, `min_p: 0.9`, and 0.727 is under
the floor), and it is recorded because it is the one instrument in the store
that reads the same turn independently of the state machine.

## 3. The day's distribution: his replies inside the gap, taken against refused

**N = 30 s**, taken from the distribution itself and not by analogy: every one
of his turns in the last day that followed a robot speech end within 30 s is in
the table below, and the next nearest is 300 s away. The pairing is each turn
against the MOST RECENT `body.speaker` drained row at or before it.

**3 of 10** of his replies within 30 s of the robot's last audible frame were
refused as overheard; **7 of 10** were taken. Of the remaining **47 of 57**
turns on his channels in the day, every one sat **>= 300 s** from any drained
frame (46 refused, 1 taken) -- room speech, not replies.

| turn | ts | source | gap to the robot's last drained frame |
|---|---|---|---|
| 12070 | 2026-10-28T15:25:26.291Z | voice | 29.669 s |
| 12072 | 2026-10-28T15:25:53.390Z | voice | 8.852 s |
| **12074** | **2026-10-28T15:27:01.087Z** | **overheard** | **10.525 s** |
| 12110 | 2026-10-28T16:26:57.474Z | voice | 5.542 s |
| 12112 | 2026-10-28T16:27:20.564Z | voice | 5.247 s |
| **12114** | **2026-10-28T16:28:17.792Z** | **overheard** | **4.383 s** |
| 12155 | 2026-10-29T03:50:20.042Z | voice | 5.087 s |
| **12157** | **2026-10-29T03:51:03.742Z** | **overheard** | **6.662 s** |
| 12158 | 2026-10-29T03:51:11.378Z | voice | 14.298 s |
| 12160 | 2026-10-29T03:51:51.733Z | voice | 17.215 s |

```
WITH spk AS (
  SELECT ts AS end_ts FROM ledger
   WHERE source='gateway' AND json_extract(json,'$.event')='body.speaker'
     AND json_extract(json,'$.end_reason')='drained'
     AND ts >= '2026-10-27T00:00:00Z'
), t AS (
  SELECT id, ts, source, speaker, substr(text,1,55) AS t55,
         (SELECT MAX(end_ts) FROM spk WHERE spk.end_ts <= turns.ts) AS last_end,
         (julianday(ts)-julianday((SELECT MAX(end_ts) FROM spk
            WHERE spk.end_ts <= turns.ts)))*86400.0 AS gap_s
    FROM turns
   WHERE role='user' AND source IN ('voice','web','overheard')
     AND ts >= '2026-10-28T04:05:00Z'
)
SELECT id, ts, source, speaker, round(gap_s,3), last_end, t55
  FROM t WHERE gap_s < 30 ORDER BY ts;
```

and the banded form, with the denominator the table above cannot show:

| band | refused | taken | n |
|---|---|---|---|
| 0-10 s | 2 | 4 | 6 |
| 10-30 s | 1 | 3 | 4 |
| 30-300 s | 0 | 0 | 0 |
| >= 300 s | 46 | 1 | 47 |
| **total** | **49** | **8** | **57** |

**Attribution, stated and not assumed.** `source='overheard'` is the channel,
not a person. `speaker_1` is a diarisation LABEL and not Ryan: 12157, 12074 and
12114 are his by his own report of 12157 and by their text, and the 46 turns at
>= 300 s include a second label (`speaker_2`) and plainly ambient conversation.
A refusal count is not a deafness claim; the three refusals above are the
population this brief is about, and the 46 are not claimed as his replies.

### 3.1 The same shape four times over, and it is the whole mechanism

Every `unanswered` close in the day, each against the drain before it and the
drain after it:

| close | s after the PREVIOUS drain | s BEFORE the NEXT drain | next row's `window_base` | next `played_s` |
|---|---|---|---|---|
| 2026-10-28T15:26:15.311Z | 30.773 | 35.251 | gateway | 54.528 |
| 2026-10-28T16:27:45.936Z | 30.619 | 27.473 | gateway | 50.304 |
| 2026-10-29T03:50:45.891Z | 30.936 | 11.189 | gateway | 31.872 |
| 2026-10-29T03:52:04.941Z | 30.423 | 12.942 | gateway | 23.872 |

**4 of 4** fired 30.4-30.9 s after the previous drain and **11.2-35.3 s before
the next one** -- every one of them closed the conversation while the robot was
still speaking its answer -- and **4 of 4** of the following `body.speaker`
rows read `window_base: gateway`, the refused re-stamp. The two closes on
2026-10-28 are the same fault that produced 12074 and 12114. The common factor
is a LONG reply: 23.9 s to 54.5 s of robot speech against a 30 s window started
before it.

```
WITH spk AS (SELECT ts AS end_ts, json_extract(json,'$.window_base') wb,
   json_extract(json,'$.played_s') played FROM ledger WHERE source='gateway'
   AND json_extract(json,'$.event')='body.speaker'
   AND json_extract(json,'$.end_reason')='drained' AND ts >= '2026-10-27T00:00:00Z'),
 cl AS (SELECT ts FROM ledger WHERE source='social'
   AND json_extract(json,'$.event')='social.addressing'
   AND json_extract(json,'$.reason')='unanswered' AND ts >= '2026-10-28T04:05:00Z')
SELECT cl.ts, (SELECT MAX(end_ts) FROM spk WHERE spk.end_ts<=cl.ts),
 (SELECT MIN(end_ts) FROM spk WHERE spk.end_ts>cl.ts) FROM cl ORDER BY cl.ts;
```

## 4. The window's value, read from the running child

**There is no env knob for the reply window.** The control says so: an AST-free
source read of `brain/src/brain/social/addressing.py` for `getenv` or `environ`
answers **False**, and `BRAIN_SOCIAL_REPLY_WINDOW_S` -- a name invented as a
control -- is **present=False** in the child's environ. So "the knob read from
the child" is answered in two parts, and both say which instrument they are.

**(a) The gate's MODE, by driving the production parser with the child's own
values.** Brain unit MainPID 1461800, child **1461805** (`pgrep -P`),
`ExecMainStartTimestamp` 2026-10-29 03:23:03 UTC. Names read ONE AT A TIME from
`/proc/1461805/environ` printing the name and a boolean only; the values were
handed to `brain.turn.gates.GateConfig.from_env` and only its DERIVED output
printed:

```
pid 1461805: BRAIN_GATE_ADDRESSING:        present=False
pid 1461805: BRAIN_GATE_REST:              present=True
pid 1461805: BRAIN_SOCIAL_REPLY_WINDOW_S:  present=False   <- CONTROL
gates parser file : /home/ryan/Repos/Hexapod/brain/src/brain/turn/gates.py
  addressing_mode              = enforce
  addressing_mode == 'enforce' = True
  addressing_mode == 'shadow'  = False   <- CONTROL
  floor_n_present_fresh_s      = 90.0
```

A names-only read could not have said this: `BRAIN_GATE_ADDRESSING` is ABSENT
from the child, so the live mode is the parser's default, and only the parser
can report it. The corroboration is the live row: the 03:51:03.742Z
`turn_null_run` carries `n_present_fresh_s: 90.0`, the same figure the parser
derived.

**(b) The window's EFFECTIVE value, by driving the production accessors** --
`brain.social.addressing`, `__file__` asserted equal to
`/home/ryan/Repos/Hexapod/brain/src/brain/social/addressing.py`, which is the
tree child 1461805 `uv run`s:

```
REPLY_WINDOW_S            = 30.0
SPEAKER_REPORT_BOUND_S    = 5.0
Addressing(state='opening', spoke_at=100.0).window_left(100.00)  = 30.0
                                           window_left(129.99)  = 0.00999...
                                           window_left(130.00)  = 0.0
Addressing(state='open',    spoke_at=100.0).inside_window(129.99) = True
                                            inside_window(130.01) = False
step_tick(OPEN, now=+29.99 s) -> open,   no transition
step_tick(OPEN, now=+30.01 s) -> closed, reason 'unanswered'      <- the row
step_speech_ended(CLOSED)     -> closed, spoke_at stays None
step_speaker_drained(CLOSED)  -> base 'gateway'                   <- 1.1's word
```

**The effective window is 30.0 s**, and I read it by driving the production
module and its own `step_tick`, not by reading a constant and not from a config
file: the last four lines reproduce both rows of section 2 from the code the
live child imports.

## 5. What step 2 is owed by this reading

1. The base must be the end of the robot's **CURRENT** reply, not the previous
   one. The hole is that nothing re-stamps the base between the robot starting
   an answer to his turn and finishing it -- `step_voice` on OPEN stamps
   nothing, and both re-stamp edges are no-ops once CLOSED, so the close is
   unrecoverable. 3.1's table is the test material: 4 closes, each with the
   drain that followed it.
2. The floor for the window's LENGTH, from his measured gaps rather than by
   analogy: the ten replies in section 3 have gaps **4.383 s to 29.669 s**
   (refused: 4.383, 6.662, 10.525; taken: 5.087, 5.247, 5.542, 8.852, 14.298,
   17.215, 29.669), n=10, max 29.669 s. **n=10 is small and is stated as
   small**: it bounds his replies in one day, not his replies.
3. The music action is NOT the cause and a fix aimed at it would miss: no row
   in the exchange carries a tool-related or `dismissal` reason.
4. A test reproducing the exchange needs only the rows here: base at
   T, his turn at T+5.087, `step_tick` at T+30.936 (closes `unanswered`),
   speech end at T+42.125, his reply at T+48.787 (refused on pre-fix code).

## 6. Faults and deviations, mine, named

1. **I first read `turns.ts` on the assistant row as the robot's speech end**
   and had 12157 landing mid-sentence. `turns.spoken_ms` is produced audio and
   the assistant row's `ts` is not the audible end; the figure is
   `body.speaker`'s drained row, which moved the gap from "during the robot's
   speech" to **6.662 s after it** -- the opposite sign for his report. Caught
   by reading the rule before the row, and section 1.1 carries the instrument.
2. **`clauses_played` is ABSENT, not zero.** The brief names it as one of three
   instruments for the robot's spoken end. 0 rows in the window carry the key,
   so it is reported absent; the count 0 is the count of ROWS WITH THE KEY and
   is printed as such rather than as a reading of 0 clauses.
3. **`window_left` returns None on an OPEN state**, which my first probe read
   as "the window does not exist". It returns a figure only for OPENING; the
   OPEN state's instrument is `inside_window`. Both are driven in section 4 so
   the None is visible as a property of the accessor and not of the window.

---

# 296 step 2 (gx10-2): the fix

Box: gx10-2, step 2. Author: gx10-2's subagent for brief 296, written
2026-10-28 22:22 PDT = **2026-10-29T05:22Z**, both read from this box's own
clock in the call that wrote this line (`America/Vancouver`); every stamp
quoted from step 1 above is gx10-1's `Etc/UTC`. Tree `/home/ryan/build/wt-269`, branch
`wt/281-names`. Citations into `brain/` are by SYMBOL and carry no line
number: this layer is under edit.

## 7. The fix, from step 1's reading

### 7.0 The answer in one line

**The window was anchored on the robot's speech END and nothing told it a
sentence had STARTED**, so during a long reply it ran against the end of the
PREVIOUS one. The rising edge of the one speaking predicate now has a
producer, no close reads the window while it stands, and the window's LENGTH
is a floor taken from his measured reply gaps (94.344 s) instead of from his
30 s ruling alone. The recorded exchange is **REFUSED on the pre-fix tree and
TAKEN on this one**, driven through the production callers.

### 7.1 What changed, in three legs

1. **THE ANCHOR.** `addressing.step_speech_started` is new: the rising edge of
   `speaking_state.SpeakingWriter.note`, wired through
   `turn/gates.py:note_speech_started` and bound beside the falling edge by
   `app._bind_speech_edges` (renamed from the end-only bind, which now lies
   about what it does). It stamps `Addressing.speaking_since`, transitions
   nothing and -- like its twin -- is a NO-OP on CLOSED, so it cannot quietly
   open a conversation off the robot's own audio. `step_speech_ended` clears
   the mark in the same edge that sets the base, because the two are one
   instant. `inside_window` and `window_left` read the mark first: while the
   robot is speaking the window has not started, so `step_tick`'s `silence`,
   `unanswered`, `decay` and `departure` arms all decline, and `step_voice`'s
   OPENING arm admits rather than closing by `silence`.
2. **THE LENGTH.** 7.2 below.
3. **THE TOOL TURN IS A PIN AND NOT A CHANGE.** Section 2.2 above refutes it
   as a cause -- no row in the exchange carries a tool-related or `dismissal`
   reason -- so the brief's "the music action not ending the exchange" lands
   as an arm (`test_A_TOOL_TURN_DOES_NOT_END_THE_EXCHANGE`) that drives the
   speak/tool/speak shape and asserts OPEN with no close of any reason. A
   code change aimed at it would have been a fix for a cause the reading
   refuted.

### 7.2 The window's length: which figure was taken, and why

**The figure is 94.344 s**, `REPLY_FLOOR_S = sqrt(29.669 * 300.0)`, and
`REPLY_WINDOW_S = max(DECISION_103_WINDOW_S, REPLY_FLOOR_S)` so that Ryan's
30 s stays a lower bound the measurement may only raise.

The population is section 3's, unchanged and not re-queried here: his
**10 replies**, gaps 4.383 s to 29.669 s, and his **47 other turns**, every
one >= 300 s from a drained frame, with **0 of 57** in the band between.

Three candidate figures, and why the first two were refused:

| figure | value | why not |
|---|---|---|
| the measured maximum | 29.669 s | with n=10 the distribution-free chance his NEXT reply is slower than all ten is 1/(n+1) = **9.1 percent**; and 29.669 < 30.0, so the change would be **INERT** -- a floor that announces itself by doing nothing |
| a quantile of the ten | <= 29.669 s | same tail, and it is a figure about the sample rather than about the decision |
| **the empty band's geometric mean** | **94.344 s** | the only placement the measurement itself offers: scale-free, the same 3.18x ratio from the slowest reply he made as from the nearest turn that was not one |

**What it reclassifies: nothing measured.** All 10 replies stay inside the
window, all 47 other turns stay outside it; the arm is
`test_THE_FLOOR_RECLASSIFIES_NOTHING_THE_DAY_MEASURED`. The selection in
section 3 was `gap_s < 30`, which looks like censoring at exactly the
quantity being sized -- it is not, because the banded table shows the 30 s to
300 s band empty, so there was nothing for the cut to hide. That is stated
rather than assumed: a truncated sample would make this floor unsafe.

**n=10 IS SMALL AND IS STATED AS SMALL**, as section 5.2 asks. It bounds his
replies in ONE DAY. The direction of the risk is the one his rulings have
always pushed (94: 12 to 20 s; 103: 20 to 30 s, "I think this is too
agressive"), and there is no recorded complaint of the opposite. Step 3's
live read is what prices it.

**It is the reply window ALONE.** 260's absence hysteresis was spelled
`REPLY_WINDOW_S` because the two figures happened to be equal; it keeps 30.0 s
under its own name, `ABSENCE_HYSTERESIS_S`, because it was sized against
perception's 13.5 s re-keys (results 259 3.2) and nothing here is a reading
about those. Without the split this landing would have tripled the departure
clock silently.

### 7.3 Red before, green after, on the exchange itself

`bench/296/replay_exchange.py` drives step 1's five instants through the
production callers and prints what the gate did. It takes the rising-edge
bind with `getattr`, so ONE file runs on both trees.

**Pre-fix** (`bench/296/prefix-replay.txt`, src at `9231dd68`):

```
rising-edge hook present: False
the tick at +30.936: why='unanswered' state=closed
his reply at +48.787: admit=False verdict=GateDecision(admit=False,
    which='addressing:overheard',
    reason='not addressed to the robot; stored as overheard', ...)
closes written: [('unanswered', 0)]
VERDICT: REFUSED
```

That is section 2's two live rows reproduced from the code: the `unanswered`
close and `addressing:overheard` with the live row's own `reason` string.

**Post-fix** (`bench/296/postfix-replay.txt`):

```
rising-edge hook present: True
the tick at +30.936: why='open' state=open
his reply at +48.787: admit=True verdict=GateDecision(admit=True,
    which='addressing:open', ...)
closes written: []
VERDICT: TAKEN
```

The suite arm is `tests/rules/test_296_unanswered_window.py`, 8 arms, every
one driven at a producer (his turns through `GateStack.decide`, the robot's
audio through both edges of `SpeakingWriter.note` bound as `app.py` binds
them, the Pi's end through a real `speaker_report` frame into the real
dispatcher). On the pre-fix tree the file is **3 failed, 5 errors**.

### 7.4 "No reply came" and "a reply came and was gated" stay two states

The pre-fix `unanswered` row is a claim that nothing arrived, written over a
stretch in which nothing COULD: the robot had 11.189 s of its own sentence
left, and his answer, when it came, was refused by the state that row
created. An absence is believable only once its subject was observable, so:

* the close cannot be written while the robot is speaking
  (`test_THE_CLOSE_CANNOT_FIRE_WHILE_THE_ROBOT_IS_STILL_SPEAKING`), which is
  what makes the window observable before the absence is believed;
* the close's own row still carries `overheard`, so "nobody said anything"
  (`overheard: 0`, which the live row is) is readable apart from "somebody
  did and this gate refused it", without going back to `turns`
  (`test_A_REPLY_THAT_WAS_GATED_IS_NOT_AN_UNANSWERED_CLOSE`).

### 7.5 The suspension is BOUNDED, because an unbounded one is the worse bug

A mark nothing can clear is a conversation that never closes -- brief 228's
2 h 45 m hard mute, inverted -- and `speaking_state`'s own docstring names
the case: "a gateway killed mid-reply never writes its falling edge". The
mark is believed for `SPEAKING_HOLD_S`, which is `speaking_state.CEILING_S`
**imported and not re-spelled**: the brain's two readers of one predicate
stop believing it at the same instant (perception stops at the published
row's `deadline_wall`). 180.0 s clears the longest reply this box has
measured (54.528 s, section 3.1) by 3.3x.
`test_A_LOST_FALLING_EDGE_STILL_CLOSES_THE_CONVERSATION` drives both sides of
that bound.

### 7.6 Collateral, found by the suite and named

**260's two arms stopped discriminating and were re-expressed.**
`tests/rules/test_260_window_base_is_the_rooms_end.py` placed his reply at a
literal `HIS_REPLY_S = 30.5` -- "inside 30 s of the room's end, outside the
gateway's". At 94.344 s both bases read "inside", so the first arm went RED
on its own pre-fix check and the fallback arm would have gone green while
asserting nothing. The instant is now written as `addr.REPLY_WINDOW_S +
LATE_BY_S` with `LATE_BY_S = 0.754` (results 267's measured miss, which must
stay under the 1.9 s lag or no instant separates the two bases), and the
first arm is renamed off its old `30_5`. **This is the shape the brief warns
about**: a window widened by analogy would have left two amendment arms
passing and empty.

### 7.6a The eleven other reds the widened window produced, all in tests

The first whole-suite run on the fixed tree read **11 failed, 10769 passed**
(679.8 s), and every one of the eleven was a TEST holding the old figure, not
a behaviour this change got wrong. Three shapes:

| shape | arms | repair |
|---|---|---|
| a literal offset chosen against 30 s (`now=T0 + 31.0`, `absent_since=T0 - 31.0`, `inside_window(T0 + 72.0)`) that no longer sits past the window | 6 | the offset is read from `addr.REPLY_WINDOW_S` (or `ABSENCE_HYSTERESIS_S` for the departure arm) |
| `==` on float arithmetic that was exact only because 30.0 is exact in binary (`94.34400000000005 == 94.344`; `95.34400010108948` off a 1.7e9 stamp) | 3 | `pytest.approx`, with the reason on the line |
| the derived figures on `/health` (`window_left_s == 22.5`) | 1 | taken from the constant |
| **a real surface fault** | 1 | below |

**The one that was not bookkeeping**: `speaking_since` is a third
CLOCK_MONOTONIC stamp and it reached `/health.social.addressing` the moment
it joined `as_row()` -- raw, it reads as a wall time from before the box
booted, which is fault 2 of 228 step 1b arriving again through a new field.
`tests/rules/test_social_addressing.py`'s key-set arm caught it. The stamp is
popped with `since` and `absent_since`, and the page publishes the derived
`speaking` (None off the clock, False when nothing is playing, so "not
speaking" and "cannot tell" stay two answers).

### 7.7 What this landing does NOT do

* **It does not restart anything.** gx10-2 runs no brain; the code is in the
  tree and not live. gx10-1's step 3 is the gated restart and the next day's
  count of his replies inside the window taken against refused, same query as
  step 1.
* **It leaves 3.2's and 3.3's prose reading "30 seconds" in both places,
  which is now wrong.** The audit row in `docs/architecture/personality.md`
  3.2 is MOVED by this landing and says so; the prose is the planning
  session's to rewrite (a worker moves rows).
* **It asks him nothing.** 103's 30 s is kept as the floor's lower bound
  rather than contradicted, and the question of whether a 94.344 s window is
  what he wants is answered by step 3's reading, not by a message.

### 7.8 Faults and deviations, mine, named

1. **I RAN `uv run` TWICE WITHOUT THE TWO WORKTREE GUARDS AND CREATED TWO
   VENVS.** The first, with `UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/
   .venv` (capital R -- gx10-1's path, not this box's), created
   `/home/ryan/Repos/` from nothing and printed `Creating virtual environment
   at:`, which is the exact string `tools/push_gate.sh` refuses on. The
   second, `uv run --no-sync` with the env unset, created `.venv` inside the
   worktree, where CLAUDE.md says one is never present. Both were removed
   after `find ! -newermt` over each tree returned EMPTY (26 paths each, all
   written in the minute of the call, so nothing pre-existing was deleted) and
   `/home/ryan/repos/Hexapod/.venv` -- the real one, lowercase, dated
   Sep 7 -- was confirmed untouched. Every later command exports
   `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1` in its own statement. The
   receipt's own gates set them; these were hand-runs beside it, which is
   where the guard is easiest to drop.
2. **The first version of the new test called `asyncio.run` inside an async
   arm** (copied from 260's synchronous rig) and died with "cannot be called
   from a running event loop" -- a red that was mine and not the code's. The
   dispatcher is awaited now.
3. **I nearly took the measured maximum as the floor.** It reads like "from
   the distribution", it is 29.669 s, and it would have been under the 30.0 s
   already running: a length change that changed no length, published as a
   fix. 7.2's table is written so the refusal is checkable rather than a
   sentence about care.

### 7.9 The clock fuse, kept out rather than argued safe

The new test carries **no date literal in code**: the Pi frame's `ts` is
derived from the file's own seeded wall constant
(`datetime.fromtimestamp(WALL, tz=utc)`). A literal would have put a fuse in
the tree -- `make test-clock` runs the suite 30, 180 and 400 days ahead, a
LIGHT green is ABSENT about the calendar, and 248's rule is that a `tests/`
change carrying one is proven by `make test-clock` in the worktree. The live
stamps quoted in this file's prose and in the test's docstrings are
citations, not inputs. 260's own test file still carries its literal frame
stamp and is untouched here.

# 296 step 3 (gx10-1): the live read, and his owed question answered

Box gx10-1, brief 333, gx10-1's subagent, **2026-10-30T18:07:40.779Z** (this
box's clock, `Etc/UTC`, read in the call that wrote it). A READ: no code
changed, nothing restarted. Every query and output is in `bench/333/`; the
store was read `?mode=ro`, every `ledger` query with an explicit `source=`,
every time filter `julianday()` and never a string compare.

**YES -- the robot kept listening through his quick replies. 105 of his 111
turns in the window fell inside the 94.344 s reply window and ALL 105 were
taken. Zero refusals are attributable to the window.**

**The window** starts 2026-10-29T14:11:19.708Z, the `Started brain.service`
line of the restart that published 296 step 2, read from the box (Q0), and the
read ends 18:07Z -- **27 h 56 m**. **The end it reads** is the falling edge of
the one speaking predicate (`SpeakingWriter.note` -> `step_speech_ended`),
re-stamped by the Pi (`step_speaker_drained`) -- **not `turns.spoken_ms`**; in
the store that is the gateway `body.speaker` row (122 drained, 9 cancelled,
**118 of 122 `window_base: speaker`** against 4 of 4 `gateway` pre-fix) and
`social.addressing` `reason='remark'` for the provisional base (both in Q5,
the speaker-only base in Q6). **Population** (Q1): inside the window only
`reachy` and `reachy-iv` have rows, every bench session **0**; the denominator
**111** is his 112 `source IN ('voice','web')` turns on `reachy` less the
phantom **id 12315** (18:40:25.984Z, 9 chars, no speech), excluded by id, and
`overheard` is counted separately at 209.

| outcome (Q5, Q11) | inside 94.344 s | outside | n |
|---|---|---|---|
| taken (`turns.source='voice'`) | **105** | 6 | 111 |
| refused (`overheard`, `addressing:overheard`) | **2** | 207 | 209 |
| dropped (`turn_dropped`, no turn row) | 1 (`empty`, 0 chars) | 3 | 4 |

The 207 outside sat 111.0-2,549.6 s from any base -- room speech, not replies,
and `speaker_1` is a label, not him (section 3's rule). **Gaps of the 105
taken inside (Q7, Q8): p50 5.992 s, p90 26.117 s, max 86.732 s** -- the floor
was never reached (7.6 s headroom) and nothing sits between 86.732 s and
111.003 s, so the empty band 296 step 2 placed it in is still empty. **9 of
the 105 had gaps >= 30 s** (35.9 to 86.7 s) -- the nine the pre-296 window
would have refused, the landing's yield in 27.9 h. **Taken only by name: 4 of
the 6 outside** (12294, 12297, 12359, 12725; `name`, `token='robot'`,
`closed->open`); 12319 and 12321 have no addressing row within 3 s and arrived
inside an already-OPEN conversation, which the window does not gate.

**The one named exchange, and it is HIS dismissal (Q9).** 12431 taken
(`reply`) 03:18:57.999Z, 12433 taken 03:19:06.805Z, then **12435 at
03:19:15.288Z, "be quiet, reachy!" (17 chars) -> `social.addressing`
03:19:15.111Z `open->closed` `reason: "dismissal"`, `token: "reachy"`**, robot
"Right. Going quiet."; 12437 (03:19:25.367Z, `speaker_2`, 3.880 s) and 12438
(03:19:34.885Z, `speaker_1`, 13.398 s) are refused `addressing:overheard`,
"not addressed to the robot; stored as overheard" -- what he asked for.
`dismissal` fires once in the whole window (Q13), so there is no second day.

**The mechanism (Q12).** All **21** `unanswered` closes fired **94.34-181.71 s
after the previous speech end** (pre-fix 30.4-30.9 s, 4 of 4) and **21 of 21
in silence**: each next reply's `played_s` (1.408-26.944 s) is shorter than the
gap to it (44.3-4,138.1 s) -- the pre-296 signature is **0 of 21**. Controls
are non-zero throughout (207, 220, 21), so every zero is a reading. **No
refusal class found**: his word on the floor stays his, priced at 9 rescued.
