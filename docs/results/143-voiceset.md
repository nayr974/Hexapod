# Results 143: the voiceset set — the TTS probe, the presence period, the cold warm, and the ack tone

**Box:** gx10-1. **Written:** 2026-10-05, after the restart, by gx10-1's
session.

**THERE IS NO TASK 143 BRIEF.** I checked: `docs/tasks/` holds 140, 141 and 142
and no 143. These four changes came out of the planning session's rulings on
the night of 2026-10-04/05 with **no numbered brief** — each was a reading one
of us took that night, ruled on the spot, and built.

**Why this file exists anyway.** A results file with no brief is better than
four landed changes recorded only in chat, because **a commit is not a
record** (CLAUDE.md, and task 33 E.1 cost a day proving it). Four of the seven
commits that went to origin tonight and rode the 22:51:47Z restart are these,
and without this file the only account of what they changed and why would be a
conversation nobody can query. The number 143 is taken as the next free one and
the file is named **"the voiceset set"** because that is what the receipt
scripts under `~/bench-archive/voiceset-20261005/` are called
(`receipt.sh`, `verify.sh`, `receipt.log`, `receipt2.log`, `receipt3.log`).

The fifth, sixth and seventh commits of that push are task 142 Part 0 and its
two companions, recorded in `docs/results/142-attention-and-restlessness.md`.
All seven went to origin as **`4233be90..6442f590`**, on top of gx10-2's
`4233be90`; **HEAD `6442f590`, tree
`4f57e8fc78c9ac6906dcf4810cdad37860a70c7d`**, dirty 0, box census 0 at every
gate; receipt 3 (the union) GREEN at **7,830 passed, 22 skipped, 2 deselected,
1 xfailed** x4 runs plus the replay gate x2; **gated brain restart
2026-10-05T22:51:47Z**. The full receipt text, the four gate exit codes and the
five gate clauses are in results 142 section 0 and are not repeated here except
where an item reads against them.

```
8f3b9afc  the TTS probe the app never wired, and the spacing the refractory never gave   [item 1]
52734981  the presence job gets its own period: a greeting waited 6 s for a poll         [item 2]
7ef4eee8  the warm no longer holds for want of a microphone: the greeting was cold       [item 3]
dff2ce23  the ack tone moves to the robot's first word, and never fires for a silence    [item 4]
```

---

## 1. The TTS probe the app never wired, and the spacing the refractory never gave (`8f3b9afc`)

```
122  8  brain/src/brain/app.py
127  0  brain/src/brain/gateway_voice/answering.py      (new)
89   2  brain/src/brain/social/l4.py
17   5  tests/rules/test_social_l4.py
571  0  tests/rules/test_social_tts_probe.py            (new)
19   1  tools/quiet_gate.py
```

### 1a. The cause: a guard working exactly as designed, against a caller that wired nothing

Pre-fix, `app.py` bound the words job like this
(`git show 4233be90:brain/src/brain/app.py | sed -n '2630,2645p'`, the
`tts_ok=None` on what was line **2638**):

```python
self.social_moment_task.bind_speech(
    engine=self.engine, hold=getattr(
        getattr(self, "scheduler", None), "speech_hold", None),
    tts_ok=None, speech=lambda: bool(self.config.social_speech))
```

Two defects in four lines.

**`tts_ok=None`.** The guard it defeated is the **correct, fail-closed** one at
`brain/src/brain/social/submit.py:170-175` (read tonight; the lines
reproduce):

```python
def _tts_ok(probe: Callable[[], bool] | None) -> bool:
    if probe is None:
        #: NO PROBE IS NOT A PASS. The app wires the real one; a caller that
        #: wires none is refused rather than allowed to speak into a voice path
        #: nobody checked.
        return False
```

So **the words job was refused by a guard working exactly as designed**, and
the fault was entirely on the caller's side. Every rung-4 remark the robot ever
decided to make was refused `tts_down` while the box answered throughout: the
all-time count of `social.l4` rows with `job='words', admitted=0,
reason='tts_down'` is **1,857**
(`select count(*) from ledger where json_extract(json,'$.event')='social.l4' and
json_extract(json,'$.job')='words' and json_extract(json,'$.admitted')=0 and
json_extract(json,'$.reason')='tts_down'`), of which the new module's docstring
records 799 inside one measured window (2026-10-04T21:51:19.410Z to
2026-10-05T16:05:55.162Z) and **not one admitted words row in the store**. This
is the no-caller family from a new direction: not an entry point without a
caller, but an **argument** without a value — the same shape as
`pressure=0.0` passed as a literal (139.1) and `tts_ok=None` is now the fourth
member of that set named in `tests/rules/test_social_entry_points.py:63`'s own
comment.

**`hold=getattr(getattr(self, "scheduler", None), "speech_hold", None)`
captured `None`.** `Brain.__init__` sets `self.scheduler = None`, and the
lifespan builds the scheduler about forty lines **below** this bind. The
`getattr` chain is evaluated at bind time, so it resolved against a `None`
scheduler and the hold was never wired either. A defaulted `getattr` is how a
wiring fault becomes silent: there is no attribute error to see.

### 1b. The change

`Brain._bind_social_speech(task)` (`app.py:2501`, called at `app.py:2752`), with
`tts_ok=self._tts_answering` (`:2548`) and `hold=_LazySpeechHold(self)`
(`:2547`). `_LazySpeechHold` (`app.py:1556`) resolves the hold **at the moment
of use** through the brain's own `_speech_hold()`, which already answers "which
valve is in play"; so the ordering problem is removed rather than worked
around by moving the bind.

The probe itself is a new module,
**`brain/src/brain/gateway_voice/answering.py`**: `answering(url, timeout)`
returns the reading, `tts_answering(url)` returns the bool `submit.pre_checks`
wants. **One GET at the TTS base. ANY HTTP status answers.** Only a connect
failure, a timeout or a `000` does not. `TTS_PROBE_TIMEOUT_S = 1.0`, bounded at
one second rather than the gate's 5 s because `submit.pre_checks` calls it
**synchronously** from the event loop — though only when every other door is
already open (not resting, not speaking, no run in flight), so the window in
which it can stall anything is the window in which nothing is happening.

**Why "any status answers" is the right rule, and why the test compares
verdicts rather than constants.** The rule is not a guess. It is the rule
`tools/quiet_gate.py`'s clause 4 already ran, written after the speech box
wedged on 2026-09-24 with clauses 1 to 3 reading OPEN through the whole
outage; and CLAUDE.md's Tier B case is the reason a stricter rule is wrong —
on 2026-09-25 :8004 answered **200** where the 4B had answered **401**, an
engine up and unauthenticated, and *both* mean up. A probe that demands 200
would call an authenticated, healthy voice box dead and silence the robot; a
probe that accepts 401 and 404 calls it alive, which it is. The bare TTS base
reads 401 today while `/health` reads 200.

**Why the gate keeps its own copy.** `tools/quiet_gate.py`'s docstring refuses
**both** import directions in two places — "The gate deliberately imports
nothing from `brain/`" and "Nothing under `brain/` may become an import of this
file" — and `tools/` is not a workspace member, so it is not on the brain
service's import path in any case. A third home does not exist (`base/` and
`console/` are not members either). So the arrangement is the one the gate's
own docstring prescribes for every other name it copies, and which this repo
already runs for `ALL_STATES`, `TERMINAL_STATES` and `TURN_ROLES`: **the
definition lives in one place, the gate carries a copy naming the file it came
from, and a test imports both and proves they still agree.**

And the shape of that test is the load-bearing part. **A shared constant would
have been a shared spelling** — the two-spellings fault that
`brain/row_keys.py` and `perception/row_keys.py` are held equal against — so
`tests/rules/test_social_tts_probe.py::test_the_gate_and_the_brain_agree_about_
what_answering_means` does not compare constants: it **drives both
implementations over the same table of six outcomes (200, 401, 404, 500, a
connect refusal, a timeout) and asserts the VERDICTS match**. A drift in the
*rule*, not only in the URL, is what that catches. 571 lines of test for 127
lines of module, which is the right ratio for a definition two tools share.

**No new knob** (RYAN-DECISIONS 41): the probe reads `BRAIN_VOICE_TTS_URL` on
`config.voice.tts_url`, the URL the brain already speaks to TTS on, so it
cannot probe one box and speak to another. A missing URL is **not a pass**, for
the same reason a missing probe is not.

### 1c. Also in this commit: the spacing the refractory never gave

`brain/src/brain/social/l4.py` gained `spacing_for` (`:163`),
`since_last_admitted` (`:175`), a `too_soon` check in `pre_checks` (`:257`) and
`too_soon` in `REFUSALS` (`:88`).

**Derived, not typed.** `spacing_for` returns `rows.RUNG4_REFRACTORY_S`
(600.0, `rows.py:399`) for the words job and 0.0 for everything else, and its
docstring says why it is derived from that constant and not written beside it:
`rows.L4_CAPS[L4_WORDS]` is `L4_WINDOW_S // RUNG4_REFRACTORY_S`, so the words
job's cap **is** a rate and `RUNG4_REFRACTORY_S` is the interval that rate is
made of. Only the words job has a spacing; the interpretation job's cap is
stated outright as 6/h in design 3.8 and is not an interval. `None` (never
admitted) is OPEN, and a job with no spacing is OPEN.

**SCOPED TO THE WORDS JOB, and here is why that scope is exactly right.** The
600 s refractory the cap is derived from was enforced **nowhere** on the remark
path, and the reason is structural: `moment.Gate._refuse` (`moment.py:1997`)
applies `acted_this_episode` (`:2018`) and `refractory` (`:2020`) only under
`if isinstance(who, str)`, and **every rung-4 act carries `who IS NULL`**. So
no refractory has ever applied to a remark — the per-person refractory is
structurally unable to fire on a candidate with no target. `too_soon` in
`l4.pre_checks` is the fix for rung 4 specifically, at the one place in the
path that knows which job it is.

**Rungs 0 to 3 still have no refractory** (595 who-less rung-2 acts before
tonight), and that is **gx10-2's to rule, as its own task**. This box did not
touch it.

### 1d. THE LIVE READING for item 1 — the first admitted words row the store has ever held

```sql
select substr(ts,12,8) t, json_extract(json,'$.job') job,
       json_extract(json,'$.admitted') admitted, json_extract(json,'$.reason') reason
  from ledger
 where json_extract(json,'$.event')='social.l4' and ts>='2026-10-05T22:51:48'
 order by id;
```

```
22:52:10  words      1  (none)
22:52:10  words      0  too_soon
22:52:10  words      0  too_soon
22:52:10  words      0  too_soon
22:56:49  interpret  1  (none)
23:01:48  interpret  0  capped
```

**Both halves of the commit are in those four rows.** The first words row is
`admitted=1` — the probe passed, which it could not do while the app wired
`None`, so that is the first admitted words row in a store holding 1,857
`tts_down` refusals. The next three are `too_soon` — the spacing holding, in
the same second, against exactly the burst the missing refractory had always
let through.

And the correspondence to `social.act` is checkable rather than inferred. The
four rung-4 `social.act` rows at 22:52:10 read `delivered` 1, 0, 0, 0, and a
join from `social.act`'s `parts[0]` to `social.l4`'s `run_id`:

```sql
select a.t, a.delivered, a.part, b.admitted, b.reason from
 (select substr(ts,12,8) t, json_extract(json,'$.delivered') delivered,
         json_extract(json,'$.parts[0]') part from ledger
   where json_extract(json,'$.event')='social.act'
     and json_extract(json,'$.rung')=4 and ts>='2026-10-05T22:51:48') a
 left join
 (select json_extract(json,'$.run_id') rid, json_extract(json,'$.admitted') admitted,
         json_extract(json,'$.reason') reason from ledger
   where json_extract(json,'$.event')='social.l4'
     and json_extract(json,'$.job')='words' and ts>='2026-10-05T22:51:48') b
 on a.part=b.rid;
```

```
22:52:10  delivered 1  part r29a6092c34d0  admitted 1
22:52:10  delivered 0  part (null)         (no match)
22:52:10  delivered 0  part (null)         (no match)
22:52:10  delivered 0  part (null)         (no match)
```

The one delivered remark carries the admitted words row's run id; the three
refused carry **no run id at all**, because no run was ever created for them.
That is the spacing refusing a speech before it costs an engine call, which is
the cheap end of the refusal to be on.

`clients = 0` on all four is **by construction** and means nothing here:
`perform.py:167`'s comment says so outright ("A remark is not a frame: it is a
turn on Ryan's session, and its delivery is the run's terminal. 0 rather than a
borrowed number, with the reason said here so nobody reads it as 'nobody
heard'").

### 1e. Twenty-five minutes of it: the spacing holding, with rows instead of a test

Re-read at **2026-10-05T23:16:35Z**, every `social.l4` row for the words job
since the boot (32 rows):

```sql
select substr(ts,12,12) t, json_extract(json,'$.admitted') a,
       json_extract(json,'$.reason') r
  from ledger
 where json_extract(json,'$.event')='social.l4'
   and json_extract(json,'$.job')='words' and ts>='2026-10-05T22:51:48'
 order by id;
```

```
22:52:10.898  admitted 1
22:52:10.903  admitted 0  too_soon      23:09:06.487-.494  x6  too_soon
22:52:10.906  admitted 0  too_soon      23:10:57.259-.265  x5  too_soon
22:52:10.912  admitted 0  too_soon      23:12:31.719-.726  x6  too_soon
23:06:59.808  admitted 1                23:16:08.971-.977  x5  too_soon
23:06:59.814  admitted 0  too_soon
23:06:59.816  admitted 0  too_soon
23:08:19.181-.184  x3     too_soon
```

**Two admitted words calls in twenty-five minutes, and they are 854.9 s
apart** (22:52:10.898 to 23:06:59.808) against a `spacing_for('words')` of
**600.0 s**. **Thirty refusals, every one of them `too_soon`** — not one
`tts_down` since the restart, against 1,857 all-time. Both halves of the commit
are in that table: the probe passes (so a words call can be admitted at all)
and the spacing holds (so the follow-ups are refused before they cost an engine
call).

And the matching `social.act` rows discriminate in exactly the same place
(`who` reduced to its shape; `render` never selected, it is the words):

```
22:52:10  rung 4  who NULL    x4   delivered  1, 0, 0, 0
23:06:59  rung 4  who NULL    x3   delivered  1, 0, 0
23:08:19  rung 4  who NULL    x3   delivered  0, 0, 0
23:09:06  rung 4  who NULL    x6   delivered  all 0
23:10:57  rung 4  who NULL    x5   delivered  all 0
23:12:31  rung 4  who NULL    x6   delivered  all 0
23:16:08  rung 4  who NULL    x5   delivered  all 0
```

**In each of the first two bursts the first row delivers and the rest read
`delivered 0`; in every later burst nothing is delivered at all**, because the
600 s window had not reopened. That is `too_soon` refusing the follow-ups out
of `rows.RUNG4_REFRACTORY_S`, which is what section 1c claims from the source —
now with live rows. **The speech is spaced.**

**What is NOT fixed, and is not this commit's to fix.** The **acts upstream**
are still produced three to six at a time, and on rung 2 thirteen at a time:

```sql
select substr(ts,12,8) sec, json_extract(json,'$.rung') rung,
       case when json_extract(json,'$.who') is null then 'NULL' else 'person' end who,
       count(*) n, sum(json_extract(json,'$.delivered')) delivered
  from ledger where json_extract(json,'$.event')='social.act'
   and ts>='2026-10-05T22:51:48' group by sec, rung, who order by sec;
```

The sharpest instance is **23:00:22, where THIRTEEN rung-2 `composed` acts land
inside one second, all `who NULL`, all `delivered 1`** (13, not 14: the count
is confirmed both by the row listing and by the `GROUP BY`, and
`social.initiate`'s own row for that occasion reads `decided 13`). The pattern
across the whole window is clean: **every act with a person key is a lone row
at its stamp; every burst is who-less.** That is the same
`isinstance(who, str)` gap (`moment.py:2018`, `:2020`) on rung 2 — the live
form of the 595 who-less rung-2 acts already named — and it is **gx10-2's task
(rungs 0 to 3, its own arming read, as agreed)**, not fixed by anything in
these seven commits. `too_soon` is scoped to the words job and rung 4 **by
design**, because that is the one job whose cap is an interval.

(Correcting a slip in my own earlier account: the four-in-one-second shape is
**rung 4 for remarks AND rung 2 for the composed burst** — one guard, two
rungs. Describing it as rung 4 only understated it.)

**One honest limit.** I have **not** established what a `composed` rung-2 act
does to the head, so nothing here says the thirteen moved the robot's gaze.
What the rows do support is that the gaze policy looks healthy in the same
window: **27 `social.gaze_policy` rows this boot, 12 of them `follow`, the
latest `follow` at 23:16:08Z**, with `state.room_now.n_present` 1 at
23:16:39Z. So the burst sits **beside** a following head rather than visibly
disturbing it. Whether it reaches the body at all is an open question for
whoever takes rungs 0 to 3.

---

## 2. The presence job gets its own period (`52734981`)

```
41   3  brain/src/brain/mind_loop/loop.py
10   2  tests/rules/test_mind_loop.py
8    2  tests/rules/test_mind_presence_wakes.py
214  0  tests/rules/test_presence_greeting_latency.py   (new)
```

### The cause

`brain/src/brain/mind_loop/loop.py`'s `TICK_S = 10` — pre-fix at line **113**
(`git show 4233be90:…/loop.py | sed -n '110,118p'`; it is at `:119` on HEAD) —
was shared by four jobs, the presence job among them. Its provenance is in the
comment beside it: "`IV:83`: `TICK_INTERVAL_S`, 10 s, 'the tick floor was a
model-speed bound'". A model-speed bound is the wrong bound for noticing that
somebody walked in: **a greeting waited up to 6 s for a poll** before anything
else in the chain even started.

### The change

`PRESENCE_S = 1` added (`loop.py:148`) and `PRESENCE_JOB` registered with it
(`loop.py:1333`, `every_s=PRESENCE_S`). `TICK_S` is **deliberately not
retuned** — its own comment now says so, at `loop.py:114-118`: the four other
jobs keep the model-speed bound, because the argument for one second applies to
presence and to nothing else in that set. A shared constant split by the one
consumer whose question is different, rather than a constant moved for
everybody.

### The live reading — and the witness is the TABLE, not the constant

```sql
select key, schedule, last_status, last_start from jobs
 where key in ('mind_presence','mind_agenda','social_interpret') order by key;
```

Read at 2026-10-05T23:04:29Z:

```
key               schedule    last_status  last_start
mind_agenda       every 600s  success      2026-10-05T23:01:48.263Z
mind_presence     every 1s    success      2026-10-05T23:04:28.860Z
social_interpret  every 300s  success      2026-10-05T23:04:28.860Z→(23:01:48.274Z)
```

(`social_interpret`'s `last_start` is 23:01:48.274Z; the three rows were read
in one query at 23:04:29Z.)

**`mind_presence` reads `every 1s`** against `mind_agenda`'s `every 600s` and
`social_interpret`'s `every 300s`, and `last_start` is 0.1 s before the read,
which is a job that is actually running at that period. **The constant in the
file is not the witness** — CLAUDE.md's rule is that a knob declared and read
is not a knob consulted, and the same holds for a schedule: what proves the
period is the scheduler's own row for the registered job, with a `last_start`
that moves.

Note the schema trap recorded in section 6: there is no `period_s` and no
`every_s` column on `jobs`. The period lives in `schedule` as the **text**
`every 1s`.

---

## 3. The warm no longer holds for want of a microphone (`7ef4eee8`)

```
60  8   brain/src/brain/context/warm_loop.py
70  42  tests/test_prefix_warm_periodic.py
```

### 3a. First, the retraction — because it preceded the fix and reached the planning session

**I was wrong about the cause once, in a way that reached the planning session
as an objection, and it is recorded before the fix it nearly displaced.**

I claimed tonight's greeting spent its 12.4 s on the **WIRE PRIORITY** from
`deliver.py:669`. That line is `proposer_turn`'s — the **inner voice's**
(`def proposer_turn` at `deliver.py:636`; `wire_priority=AMBIENT_PRIORITY` at
`:669`, and `AMBIENT_PRIORITY = 1` at `gateway/gateway.py:73`) — and its own
comment says what it is for: "the robot's daydream competed with Ryan's own
voice on equal footing". **The greeting does not ride that line.** The citation
was right about the file and wrong about the caller, which is the worst kind of
wrong because the line reproduces. It was **retracted in full** and this
paragraph is the record of it.

For completeness, the greeting's own act **does** ride priority 1 (section 3d's
22:52:10.882 row reads `priority 1`), which is exactly why the wrong citation
was plausible: the number agreed with the hypothesis. It agreed for a different
reason, and a number that agrees with the hypothesis is the one to check
hardest.

**The real cause is a cold prefix.** At arrival there is no microphone open, so
the periodic warm **held**, so the prefix was cold, so the greeting's first
engine call paid `cached_tokens 0` against 22,882 prompt tokens.

### 3b. The change

`PeriodicWarm.hold()`'s arm

```python
if self.open_mics() <= 0:
    return HELD_NO_VOICE
```

is **removed** (it was `warm_loop.py:283-284` pre-fix; the line that replaced
it, `warm_loop.py:300`, quotes the deleted code so a reader of the file knows
what used to be there). `HELD_NO_VOICE = "no voice session"` is **struck**
(`warm_loop.py:229` carries its epitaph; its only readers were that module and
its own test). `open_mics()` is **kept** (`warm_loop.py:336`) as a **reading**
published on `/health.prefix_warm_periodic`, because the quantity is still
worth seeing even though it no longer decides anything.

`PREFIX_WARM_PERIOD_S = 120.0` (`warm_loop.py:118`) and `TICK_S = 5.0`
(`warm_loop.py:125`) are **unchanged**: this commit removed a guard and retuned
nothing.

**"No voice in flight" is still enforced, by two PRE-EXISTING checks that both
survive**: `voice_admission.busy()` and `runs_in_flight()`, the second of which
fails closed on an unreadable answer. The removed arm was not the guard against
warming into a live turn; it was a guard against warming into an *empty room*,
which is precisely the state in which a warm is free and most valuable. The
hold ladder that remains is `HELD_OFF`, `HELD_NOT_READY`, `HELD_RUN_IN_FLIGHT`,
`HELD_INTERVAL`, cheapest first with the interval last.

### 3c. THE LIVE READING — the fix measured, not inferred

`/health` first. The probe prints its status code and the parse refuses on
`000` or 0 bytes (section 6, fault 3):

```bash
code=$(curl -s -o h.json -w '%{http_code}' --max-time 5 http://127.0.0.1:18792/health)
bytes=$(stat -c%s h.json); echo "http=$code bytes=$bytes"   # http=200 bytes=17466
```

`prefix_warm_periodic` at **23:04:29Z**:

```json
{"running": true, "period_s": 120.0, "tick_s": 5.0, "ticks": 160,
 "warms": 6, "errors": 0, "open_mics": 0,
 "held": {"the brain is not warm yet": 5, "within the interval": 149},
 "last_hold": "within the interval", "since_last_warm_s": 48.2,
 "last": {"at": 1791241463.17, "ok": true, "ms": 602,
          "prompt_tokens": 19217, "cached_tokens": 19200, "uncached": 17,
          "uncached_clean": true, "sealed_tail": true}}
```

**Six warms in thirteen minutes, every one of them at `open_mics: 0`, and the
only hold reasons in the whole window are the two that are supposed to be
there** — the boot's "not warm yet" (5 ticks) and "within the interval" (149
ticks). `HELD_NO_VOICE` does not appear because it no longer exists.
**Under the old code the count in this window would have been ZERO**: the
removed arm would have returned on every single tick, because no microphone was
open at any point in the window. That is the cause closed at the source, and
the figure is the count, not an argument.

Now the rows, which are the real instrument because `/health`'s counters are
cumulative. **The warm rows are `model_gateway` rows and are double-encoded**,
so `json_extract(json,'$.event')` is NULL on every one of them and a census by
event name returns an empty set — the documented trap, and it cost two wrong
reads tonight (section 6, fault 6). The working form:

```sql
with u as (select ts, json_extract(json,'$') j from ledger
            where ts >= '2026-10-05T22:51:48' and json_type(json)='text')
select substr(ts,12,12) t, json_extract(j,'$.periodic') per,
       json_extract(j,'$.prompt_tokens') prompt, json_extract(j,'$.cached_tokens') cached,
       json_extract(j,'$.uncached') unc, json_extract(j,'$.uncached_clean') clean,
       json_extract(j,'$.sealed_tail') sealed, json_extract(j,'$.warm_pass_state') state,
       json_extract(j,'$.ttft_ms') ttft, json_extract(j,'$.total_ms') total
  from u where json_extract(j,'$.periodic') is not null order by ts;
```

**The discriminator is the key `periodic`**, exactly as the baseline note said,
and **not** `warm_periodic`. 16 rows this boot carry it; 11 fall inside the
13-minute window below. There is **no `purpose` key and no `engine_s` key** —
the timing keys are `ttft_ms` and `total_ms`, and the key list
(`select j.key … from ledger l, json_each(json_extract(l.json,'$')) j …
group by j.key`) is the first thing to run on this surface:

```
cached_tokens completion_tokens deadline_s error error_message finish_reason
method periodic prefix_cache_hits prefix_cache_queries prefix_id priority
prompt_tokens reasoning_tokens request_id sealed_tail system_sha tags tier
total_ms ts ttft_ms uncached uncached_clean warm_pass warm_pass_limit
warm_pass_state
```

The eleven rows, all tier a, all `tags {"consumer":"warm"}`:

```
t              periodic prompt  cached  uncached clean sealed pass warm_pass_state     ttft_ms   total_ms
22:52:09.231      0      17617      0     34367    0     1     1   growing             19699.9   20072.1
22:52:10.946      0      17617  16000      1617    1     1     2   growing              1286.4    1688.0
22:52:13.211      0      17672  17600      1689    0     1     3   incomplete_at_cap    1022.7    2243.7
22:52:13.355      0      19217  17600      1689    0     1     1   growing              1836.1    2189.8
22:52:16.386      0      19217  17600      3913    0     1     2   stable               1090.4    3010.2
22:54:19.514      1      19217  19200      2313    0     1     1   single_pass           623.0    1051.9
22:56:20.269      1      19217  19200        17    1     1     1   single_pass           266.6     553.6
22:58:20.998      1      19217  19200        17    1     1     1   single_pass           306.5     660.2
23:00:21.697      1      19217  19200        17    1     1     1   single_pass           257.7     588.4
23:02:22.415      1      19217  19200        17    1     1     1   single_pass           246.4     577.3
23:04:23.165      1      19217  19200        17    1     1     1   single_pass           284.2     587.7
```

(The key names are `warm_pass`, `warm_pass_limit` and `warm_pass_state`; an
earlier transcription of this table called them `pass` and `pass_state`, and
`$.pass_state` returns NULL. Corrected here, read tonight.)

**The six `periodic=1` rows are the six warms `/health` counts.** Their
spacings are 120.755, 120.729, 120.699, 120.718 and 120.750 s — the 120 s
cadence running clean, `PREFIX_WARM_PERIOD_S` unchanged and not drifting. From
**22:56:20 onward every warm reads prompt 19,217 / cached 19,200 / uncached 17
/ `uncached_clean` true / `sealed_tail` true at 246–306 ms TTFT and 553–660 ms
total.** That is a fully sealed warm prefix, held warm **with no microphone
open anywhere in the window**, which is the state the removed guard used to
forbid.

**Cost, against the baseline (40 warms / 36.39 engine-s over an hour, cached
24,000–27,200 of prompt 24,017–27,217):** steady state here is **0.59 s per
warm** against the baseline's 0.91, on a smaller prompt (19,217 against
24,017–27,217). The eleven rows together cost **33.22 s**, but **that figure is
dominated by the boot's build-up and must not be quoted as the warm's hourly
cost**: the five `periodic=0` rows are 29.2 s of it and the **six real periodic
warms are 4.02 s.** Both numbers with the split, or neither.

**One caution on the `uncached` column, and it is now resolved to an arithmetic
identity but not to a writer.** `uncached` is **not** prompt minus cached on
the multi-pass rows: row 1 reads prompt 17,617 / cached 0 with uncached 34,367
(about twice the prompt), row 3 reads 17,672 / 17,600 with uncached 1,689 where
the difference is 72, row 5 reads 19,217 / 17,600 with uncached 3,913 where the
difference is 1,617. On every `single_pass` row it **is** self-consistent
(19,217 − 19,200 = 17). Reading the two cache columns on the same rows resolves
the shape: **`uncached` = `prefix_cache_queries` − `prefix_cache_hits` on 11 of
11 rows** (34,367−0; 17,617−16,000; 36,889−35,200 twice; 21,513−17,600;
21,513−19,200; 19,217−19,200 ×5), where `prefix_cache_queries` **accumulates
across the cycle's passes** and `prompt_tokens` does not. So the field is a
per-cycle accumulator, which is the label-not-the-arithmetic family CLAUDE.md
records from task 53. **The writer has not been read.** The identity above is a
fact about the row, not a claim about the code, and **nobody should fit
anything to `uncached` on a multi-pass row** until the writer is read. Named as
an open item in section 7.

### 3d. THE RESIDUAL, which is the honest part

One non-periodic row in the same window is the greeting's shape, reproduced:

```
22:52:10.882  tier a  priority 1  prompt 16750  cached 0  completion 29
              ttft_ms 11668.3  total_ms 21748.0  finish stop
              tags {"consumer":"turn","run_id":"r29a6092c34d0","session":"reachy"}
```

A real act at priority 1 with **cached 0 and an 11.67 s TTFT** — that is
tonight's 12.4 s engine leg, reproduced 22.5 s after the boot, in the same
second as the focus raise and the four remarks, and on the same `run_id` the
one admitted words row carries (section 1d).

**And the reason is not the removed guard.** The prefix was still `growing` at
22:52:09 and did not reach `stable` until 22:52:16, so the first act landed
**inside the build-up window** and paid a cold prefix anyway. So the fix must
be stated exactly: **it makes the steady state warm and it does not cover the
first few seconds after a restart**, where the first act can still be cold
because the prefix is still being built. That is a **residual to name, not a
regression**, and it is the second time tonight that a restart's own first
seconds were the thing nobody had measured (the other is the gaze relay's
boot-settling WARNING at 22:51:48,264).

**The other non-periodic rows, for the denominator**: two `embed` rows at
22:51:48 and one at 22:52:10 (prompt 50, 50, 32, completion 1 each — the recall
path), and five **tier b** rows at 22:56:49 ×2, 23:01:50 and 23:04:32 ×2
(prompt 174–335, cached 0, completion 15–122, ttft 310–1,834 ms) — the interpret
and social calls, cold by design on Tier B.

### 3e. The boundary snapshot: stale, and never needed in the first place

A boundary snapshot for the rest of the hour was saved at
`~/bench-archive/voiceset-20261005/warm-boundary.txt` and
`health-boundary-2026-10-05T23:04:14Z.json`, because `/health`'s counters are
cumulative and have no window without one. **The snapshot is stale and must not
be used as written**, and finding that out is section 6's fault 7:

| | the boundary file, stamped 23:04:14Z | my own `/health` read, 23:04:29Z |
|---|---|---|
| `ticks` | 61 | **160** |
| `warms` | 2 | **6** |
| `since_last_warm_s` | 32.8 | 48.2 |
| `last.at` | 1791240980 (**22:56:20Z**) | 1791241463 (**23:04:23Z**) |

Fifteen seconds apart at a 5 s tick cannot be 99 ticks, so the file stamped
23:04:14Z holds a body from about **22:56:53Z**, roughly 7.4 minutes stale. A
first-hour delta computed from it would under-count the warms by **four**. The
file is left in place as the record of the attempt, renamed
`STALE-DO-NOT-SUBTRACT-body-from-2256-named-2304.json`, with a VOID note
appended to `warm-boundary.txt` naming the arithmetic.

**And then the better correction, which the orchestrator made on re-reading it
at 23:20Z: the snapshot was never needed at all.** The brain *restarted* at
2026-10-05T22:51:48.223Z, so `/health`'s cumulative counters **start at zero
there**. The first hour's delta is simply the value read at **23:51:48Z**,
subtracting nothing. The ledger's `model_gateway` rows are per-call and
absolute as well, so the hour's warms are countable with a `ts` bound and no
snapshot in the picture. A restart hands you a free boundary, and reaching for
a snapshot across one is the extra moving part that then went wrong: the
instrument was not merely stale, it was *unnecessary*, which is the cheaper
lesson of the two. The hour's full delta (window closing **23:51:48Z**) is
still owed; this section is the first twenty-eight minutes, and at 23:20:01.626Z
the counter read `ticks=337 warms=13 errors=0 open_mics=0` — thirteen warms in
28.2 minutes, a cadence of about 27.7/hour against the 30/hour a 120 s period
implies, every one of them with no microphone open.

The rule this cost, written where the next reader will need it: **a snapshot
embeds the instant its BODY was fetched, in the same call as the fetch, with a
monotone counter printed beside it** — see
`health-2026-10-05T23:20:01.626Z.json`, whose name and body agree because the
stamp was taken in the call that fetched it. And before taking a boundary at
all, ask whether a restart has already given you a zero.

---

## 4. The ack tone moves to the robot's first word (`dff2ce23`)

```
233  18  brain/src/brain/body/sfx.py
331  29  tests/rules/test_body_sfx.py
```

### The cause, in Ryan's words

> "what did the robot just do? it made a tone like a telephone and it's eyes
> lit up, but it said nothing"

The chirp fired at the **ack** for every turn, including the robot's own
self-initiated ones. For a person's turn the tone means "I heard you" and the
ack is exactly where it belongs (Ryan, 2026-09-15: "yes I would like an
acknowledgement chirp"). For a turn the robot produced itself there is nothing
to acknowledge: the tone is a **promise of speech**, and a promise made 16 s
before any speech — or before a run that reaches its terminal having said
nothing at all — is a telephone noise followed by silence.

### The change

`brain/src/brain/body/sfx.py`: **a person's turn chirps at the ack; a robot
turn chirps at its first `assistant_delta` or NOT AT ALL.** The ack-time arm is
`sfx.py:528-531` (gated on `_person_spoke`), the first-word arm is
`sfx.py:559-580` (the `assistant_delta` branch), and the drop is `sfx.py:591-599`
— a run that reaches its terminal with no `assistant_delta` drops the promise
and counts it, rather than paying it out late.

**`_person_spoke(frame)` (`sfx.py:870`) requires BOTH `via` and `trigger`, and
the `and` is load-bearing.** A reader will otherwise read the conjunction as
redundant, because either field alone is sufficient *today*: `via` is the
documented one ("`via` names the channel a PERSON arrived on, and nobody
arrived") and all four robot-initiated builders set it to None
(`presence.turn_for`, `submit.remark_turn`, `deliver.proposer_turn`,
`deliver.deliver_turn`); `trigger` is the one the admission table owns and
every builder sets it explicitly because it decides priority. The reason for
the conjunction is that **`Turn.via` and `Turn.trigger` both DEFAULT to
`"voice"`** — `turn/turns.py:36-37`, read tonight, and the lines are exactly
those two:

```python
trigger: str = "voice"
via: str | None = "voice"
```

— **the person value**. So a new robot-initiated builder that forgot one field
would read as a person's on that field alone: the default-that-selects-a-
pipeline fault, and the wrong direction here, because it brings the tone back
16 s early. Under `and`, getting **either** field right gives the safe answer,
and `tests/rules/test_body_sfx.py` drives all four production builders and
asserts both. The function never raises, and an unreadable frame reads as the
**robot's**, which defers the chirp rather than sending it early — late is a
tone before speech, early is a tone before silence.

### The live reading

New counters on `/health.body.sfx` (`sfx.py:392-398`, published at
`sfx.py:436-442`), read at 23:04:29Z:

```
ack_at_ack 0,  ack_at_first_word 1,  ack_dropped_unspoken 0
(with ack_sent 1, utterances 1, ack_suppressed_speaking 0, rows 3, row_errors 0)
```

`ack_at_ack + ack_at_first_word` is `ack_sent` decomposed by **which arm took
it**; `ack_dropped_unspoken` is the promises never paid. One turn in the window
and the tone landed at the **first word**, which is the new arm, and nothing was
dropped. One observation is one observation — section 7 says what is still owed.

---

## 5. The boot's own first rows, and the gate

A publish's step line reads the boot's own first rows, because a swallowed
exception is a WARNING nobody counts.

### The gate

All five clauses OPEN, chained `exit=0`:

```
CLAUSE 1 OPEN  no non-terminal run in the window
CLAUSE 2 OPEN  no engine-side ERROR run since the engine last began serving
CLAUSE 3 OPEN  Tier A answers /v1/models 200 at the port read from its own argv
CLAUSE 4 OPEN  STT and TTS answering
CLAUSE 5 OPEN  600 s of Ryan's own quiet since his last turn — his quiet is 10211.7 s
GATE OPEN (exit 0)
```

Clause 4 is the clause item 1's new module shares its rule with, and it opened
at this restart; clause 5's waiver is section 7's open item and cost nothing
here (his quiet was 10,211.7 s).

### The boot

* brain wrapper pid **171169**, child **171177**. The child is the process that
  does the work and the one an environ is read from: **3 fds on
  `hexapod.db`**, the wrapper 0. Old wrapper **1919776** (recorded in
  `~/bench-archive/voiceset-20261005/oldpids.txt`).
* Cgroup `/user.slice/user-1000.slice/user@1000.service/app.slice/brain.service`,
  compared **character for character** against this shell's
  `…/app-org.gnome.Terminal.slice/vte-spawn-8eff9115-….scope`; they differ, so
  the brain is not in the terminal's scope. `NRestarts 0`,
  `ActiveState active`, `ExecMainStartTimestamp Mon 2026-10-05 22:51:47 UTC`.
* `brain_started` **2026-10-05T22:51:48.223Z**; `history_reseed`
  **2026-10-05T22:51:49.146Z** — a **0.923 s** lag, inside the step line's "a
  reseed within 5 s of `brain_started`" clause. That clause has four states and
  this is **state one**: it ran and it wrote. (A second `history_reseed` at
  22:52:11.147Z is mid-session and legitimate — a reseed can arrive mid-session
  and does not borrow the next boot's bound.)
* `brain.log` is `~/.local/state/hexapod/log/brain.log` — **7,624,880 lines,
  501 MB** — and the denominator is printed first on purpose. Bounded to
  [2026-10-05 22:51:47, 22:52:47) by **epoch arithmetic** in the log's own
  **space-separated** stamp format, anchored `^2026-`:
  **269 lines, 0 ERROR, 1 WARNING, 0 CRITICAL.** The unbounded control over the
  same 40,000-line tail (39,981 anchored lines) reads ERROR 0, WARNING 1, so the
  window's counts are the tail's and the window is not empty.
* The one WARNING, read as a **field-restricted** match rather than a raw line:
  `22:51:48,264 WARNING brain.body.gaze_relay: gaze relay: stale (1199 ms old
  against a 400 ms horizon)` — 41 ms after `brain_started`, a boot-settling
  line, and the same "the restart's own first seconds" shape as section 3d's
  cold greeting.
* The five knobs the new child runs with, read **one name at a time** from
  `/proc/171177/environ`: `BRAIN_SOCIAL_ANSWER=1 BRAIN_SOCIAL_INTERPRET=1
  BRAIN_SOCIAL_MOMENT=1 BRAIN_SOCIAL_SCENE=1 BRAIN_SOCIAL_SPEECH=1`. Also
  `BRAIN_PORT=18792`.
* `state.room_now` reads `n_present 1`, `updated_at 2026-10-05T23:04:51Z` — he
  is present. (A `state` row answers "what is it now" and never "how long has
  it been"; the duration questions in this file all go to ledger rows.)
* Addresses and paths, because three of tonight's faults were paths: brain
  health on **127.0.0.1:18792** (the child also listens on :18800, and on
  10.0.0.44 and 192.168.88.1); the store at
  **`/home/ryan/.local/share/hexapod/hexapod.db`** — **share**, not state.

---

## 6. Instrument faults in this verification, mine

Seven, and they are mine. **The lesson is one sentence and it is the same
sentence every time: print the denominator — or the status code — before the
verdict, because an instrument pointed at nothing and an instrument that found
nothing print the same thing.** Faults 1, 2, 3 and 7 were each caught by
exactly that and by nothing else.

**1. The wrong store path, and sqlite3 CREATED AN EMPTY DATABASE.** I ran
`sqlite3 ~/.local/state/hexapod/hexapod.db "select …"`. The store is under
**`share`**, not `state`. sqlite3 **creates** a database at a path that does
not exist, so it answered `Error: in prepare, no such table: jobs` and left a
**0-byte file** (mtime 22:55:42) that I then had to identify as my own litter
and remove. *What caught it:* the error message happened to be honest. *Why
that is luck, not method:* a query shaped to return a **COUNT** against a table
it had also just created would have returned a row and read as "no rows". *The
fix:* the path is a variable set once from the documented location, and a read
of the store asserts a known-nonzero control in the same call.

**2. The wrong log path, and `grep -c` over a file that does not exist returns
0.** I ran `grep -c … ~/.local/state/hexapod/brain.log` — the log is
`~/.local/state/hexapod/log/brain.log` — and it printed
`ERROR/CRITICAL/Traceback in the last 2000 lines: 0`. **This is the exact fault
CLAUDE.md already records** ("`grep -c` over a FILE THAT DOES NOT EXIST returns
0"), committed again by me, on the same box, about the same file. *What caught
it:* the same line printed the denominator — `(last 2000 lines hold 0 lines)`.
*The fix that worked and is the general one:* **print the count and the
denominator first, and never write a label that asserts a condition the output
can contradict.** Section 5's log read prints 7,624,880 lines, then 39,981
anchored in the tail, then 269 in the window, then the window's counts.

**3. A failed curl parsed anyway, returning a STALE body from a different
service.** `curl -s -o h.json http://127.0.0.1:8080/health` returned
**http=000, bytes=0** and I parsed `h.json` regardless — getting a body left
over from an earlier probe of a **different** service (its routes were
`/camera/latest.jpg`, `/status`, `/healthz`, `/app/restart-previous`: the Pi's
daemon). **A failed command does not clear its output file.** The brain's health
is on 18792. *The fix:* the http code is captured with `-w '%{http_code}'`,
printed, and the parse **refuses** on 000 or 0 bytes — which is how section 3c's
read is written.

**4. Four SQL reads failed on column names I guessed before reading the
schema.** `jobs.period_s` and `jobs.every_s` do not exist — the real columns are
`id|key|ts|updated_at|writer|schedule|misfire_policy|after_guards|last_start|
last_end|last_status|running_pid|wall_cap_s`, and the period lives in
`schedule` as the **text** `every 1s`. And `social.initiate`'s `rung`,
`outcome` and `refusal` do not exist — its keys are `decided, drained, event,
held, occasion, opening, refused, skipped_answered, ts, who`. **CLAUDE.md's rule
is "the FIRST move on any unfamiliar surface is its key list"**, and I read
values first on **four** surfaces and the key list fourth. *The fix:* every
surface in this file is introduced by its key list or its `.schema`, and the
warm rows' key list is printed in section 3c for the next reader.

**5. A `json_each` key-list query failed twice, on SQL I should know.** Once
`ambiguous column name: json` — the table must be aliased,
`ledger l, json_each(l.json) j` — and once `DISTINCT aggregates must have
exactly one argument`, because `group_concat(distinct j.key, ' | ')` is
invalid. The form that works is `j.key, count(*) … GROUP BY j.key`, which is
what every key-list query in this file uses. Minor in effect and worth
recording because the **first** attempt to obey rule 4 failed on its own
syntax, which is how a session ends up reading values first.

**6. A census of warm events returned EMPTY against a `/health` that said
`warms` was nonzero, and I did not immediately read it as the documented
trap.** The warm rows are `model_gateway` rows and are **double-encoded**:
`json` holds a JSON-encoded **string**, so `json_extract(json,'$.event')` is
NULL on every one and an event-name census finds nothing. My first census of
`'%warm%'` returned empty while `/health` said `warms` ≥ 2 — **a convincing
zero**, and the contradiction between two instruments was the only thing that
stopped it being filed. `json_type(json)` is the control: **31 `text` against
888 `object`** this boot, and the `(NULL event) 31` line in results 142's
census is these rows. The working form is in section 3c. *The structural
point:* a zero from a JSON accessor is checked with `json_type` in the same
query — which CLAUDE.md says in those words — and the `|16` empty-event rows I
had already seen in an earlier census **were the same rows**, i.e. the evidence
was in front of me one census earlier.

**7. A "boundary snapshot" I wrote myself carries a body 7.4 minutes older than
its own filename.** `health-boundary-2026-10-05T23:04:14Z.json` and
`warm-boundary.txt` hold `ticks=61 warms=2 since_last_warm_s=32.8
last.at=1791240980` (22:56:20Z), and `/health` fifteen seconds later read
`ticks=160 warms=6 last.at=1791241463`. 99 ticks cannot pass in 15 s at a 5 s
tick. **This is fault 3's family in its most dangerous form**: not a failed
fetch parsed anyway, but a file **named for the instant it was written** while
carrying a body from an earlier probe — and nothing about it looks wrong,
because the content is internally consistent and the stamp is real. *What
caught it:* re-reading `/health` live and comparing a **monotone counter**
(`ticks`) against the elapsed wall time. *The fix:* a boundary snapshot embeds
the instant **the body was fetched** (the http code and the fetch's own `date
-u`, not the file's mtime) and prints a monotone counter beside it, so a stale
body announces itself; and the delta is computed against a reading taken in the
same call as the sentence that quotes it.

**The family.** All seven are one shape — **reading a value before reading the
surface**, or reading a value and not the instrument that says whether the read
happened. Faults 1, 2, 3 and 7 are the blind-instrument family CLAUDE.md
records at length; faults 4, 5 and 6 are the key-list rule, broken on four
surfaces and then on the syntax of the query meant to obey it. In every single
case what caught it was **a printed denominator, a printed status code, or a
second instrument disagreeing** — never careful reading of the output.

---

## 7. Open, named, not acted on

**From the voiceset set itself**

* ~~**`--courtesy-seconds 0` is still unapplied on this box.**~~ **CLOSED
  2026-10-05 — see §7a below.** The standing
  waiver is Ryan's (2026-10-03: "No wait. I've said multiple times nothing
  needs to consider my interactions before a restart."), the flag exists in
  `tools/quiet_gate.py` (`:259`, `:677-680`), and the edit to the **caller**
  that passes it was refused by this box's permission system as a "Security
  Weaken" when it arrived in a peer message. It needs **his word in gx10-1's
  own session, or a permission rule**. It cost nothing at this restart (his
  quiet was 10,211.7 s) and will cost the next one if he is talking.
* **The first hour's warm delta is owed.** The window closes **23:51:48Z**.
  Section 3c's 23:04:29Z reading is the boundary to subtract from (**not** the
  stale file; section 3e), and the comparison is against the baseline 40 warms
  / 36.39 engine-s with cached 24,000–27,200 of prompt 24,017–27,217. The row
  discriminator is the key **`periodic`**, **not** `warm_periodic`.
* **The cold-prefix residual in a restart's first seconds** (section 3d): the
  prefix was `growing` until 22:52:16 and the first act at 22:52:10 paid
  `cached 0` and 11.67 s TTFT. Named, not fixed, and not a regression.
* **The `uncached` column's writer has not been read** (section 3c). The
  identity `uncached = prefix_cache_queries − prefix_cache_hits` holds on 11 of
  11 rows and is a fact about the row, not about the code; nothing should be
  fitted to that column on a multi-pass row until the writer is read.
* **The first hour's remark count against an arithmetic maximum of six.** With
  `RUNG4_REFRACTORY_S = 600.0` now actually enforced on the words job
  (section 1c), an hour cannot hold more than six admitted words calls. One
  admitted and three `too_soon` in the first minute is consistent with it; the
  hour's count is the reading that confirms the spacing rather than the single
  burst.
* **Wake-to-first-audio on the next real arrival**, against tonight's 16.5 s
  decomposed as **6.0 poll + 12.4 engine + 2.1 TTS + 1.1 handoff**. Item 2
  addresses the 6.0 and item 3 the 12.4 in steady state only; the decomposition
  is what the next arrival is read against.
* **`ack_at_first_word 1` is one observation.** The three counters need a window
  with several of his turns and several robot-initiated ones before "a person's
  turn chirps at the ack" is read as exercised; `ack_at_ack` is still **0**, so
  the arm that handles **his** turns has not been seen to fire since the
  restart.
* **Rungs 0 to 3 have no refractory** — 595 who-less rung-2 acts before tonight,
  and `Gate._refuse`'s `isinstance(who, str)` guard (`moment.py:2018`, `:2020`)
  is why. **gx10-2's own task**, with its own arming read.
* **`social.initiate.drained` reports a process-lifetime cumulative counter in
  a row whose every other field is one occasion's** (`moment.py:1208` writing
  `moment.py:1308`'s accumulator). Ruled by gx10-2, which is fixing it tonight
  as its own commit. Results 142 section 7a has the arithmetic.

**Standing, from earlier records, restated in full because an abbreviated
standing fault is a drift**

* **Brief 140 (camera self-heal) is NOT STARTED**: a 503 on a stale frame, and
  the camera's state published with its duration.
* **The quiet gate's clause 5 measures "his quiet" from `role='user'` turns —
  THE DWELL WAKE WROTE.** So the quantity the clause reads is not purely his
  speech, and the waiver above makes the point moot for restarts but not for
  anything else that reads the same column.
* **`Turn.via` and `Turn.trigger` both default to `"voice"`**
  (`turn/turns.py:36-37`), the person value. Item 4's conjunction is the
  defence; the default itself is still the hazard, and the next
  robot-initiated builder is where it bites.
* **`people_in_frame`'s parse rate on the GIST's own body is UNMEASURED.** The
  17-of-19 is the **CAMERA ARM's** (results 132:247, which is the only line
  that carries the qualifier; four citations dropped it). `moment.py`'s
  `openness_for` comment now carries the correction at the site.
* **The speaker-to-person-key publication is 142 Part 2, gx10-2's**, and
  `focus_keys()`'s first arm gets stronger when it lands.

### 7a. CLOSED 2026-10-05: clause 5 is WAIVED BY DEFAULT

**His word, in this box's own session.** Ryan, 2026-10-05 ~23:3xZ, gx10-1's own
session, on being shown the item above: **"make the edit"** — which is exactly
the condition this item named ("his word in gx10-1's own session, or a
permission rule"). The word it rests on is 2026-10-03 23:4xZ, given after this
clause held one arming restart **fourteen times over thirteen minutes**: *"No
wait. I've said multiple times nothing needs to consider my interactions before
a restart."* With the earlier *"go ahead with any resets without waiting for my
confirmation"* (2026-10-02 01:5xZ) and the standing *"as I have consistently
insisted, do not hold anything for my word, downtime is never a concern"*, that
is **three distinct recorded declinings** of this courtesy, none hedged.
`docs/RYAN-DECISIONS.md` decision 42 records the choice.

**The gate already had the mechanism; only the default moved.** Nothing was
built. `--courtesy-seconds 0` already yielded OPEN with a labelled waiver line
and the elapsed printed, and a negative value was already a usage error. The
whole code change is **`COURTESY_SECONDS = 600` → `COURTESY_SECONDS = 0`**,
plus the documentation and printed wording that had to follow it, plus a new
historical constant `COURTESY_SECONDS_RULED_2026_09_18 = 10 * 60` so the ruled
figure survives as a citable value and `--courtesy-seconds 600` is the
documented way back.

**Waived is not deleted.** The elapsed since his last turn is still computed and
printed on every run with the instant it was read at, and the clause's
instrument checks still FAIL the gate: a `ts` column of two shapes and a stamp
ahead of this box's clock are refused whatever the courtesy is, because they are
statements about the instrument and not about the courtesy. 0 means the gate does
not **wait**; it does not mean the gate stops **looking**. The 2026-10-01 fault
(a restart taken at 577.8 s of his quiet with nothing asking) stays fixed in the
sense that mattered: the number is now always on the receipt.

**Why the DEFAULT and not the call sites** — the part of this that is a judgement
and is therefore recorded. CLAUDE.md's own rule about this clause is that *"The
600 s is a CLAUSE OF THE GATE, not a rule the worker remembers"*; it became a
clause precisely because nothing asked about his quiet when the figure lived in a
worker's head. **The waiver inherits that logic exactly.** A waiver carried in
each caller's flag is once again a rule the worker must remember, and the first
restart that forgets the flag waits on a courtesy he has declined three times —
which is the fourteen-holds-in-thirteen-minutes failure returning by the back
door. So the waiver lives where the clause lives. This is also why the three
historical task scripts in `~/bench-archive` (`arm.sh`, `phase-c-retry.sh`,
`arm-confirm.sh`) were **not** touched: they invoke the gate without the flag and
therefore inherit the new default, which is the point.

**The restart of 22:51:47Z was NOT affected either way.** His quiet at that gate
was **10,211.7 s**, far past both 600 and 0, so clause 5 read OPEN under the old
default and reads OPEN under the new one. This closure changes nothing about that
receipt and nothing about any reading in sections 1–6; it changes what the *next*
restart does while he is talking.

**Where it is, after the edit** (the citations in the item above have moved):
the clause's docstring section opens at `tools/quiet_gate.py:166`, the waived
case is described at `:293`, the two constants are at `:451`
(`COURTESY_SECONDS_RULED_2026_09_18 = 10 * 60`) and `:469`
(`COURTESY_SECONDS = 0`), the waiver branch is at `:766-782`, the usage line
that asks for the courtesy back is at `:374`, the summary line at `:1140` and
the flag at `:1238`. (Line numbers as of **this commit**, asserted against the
file rather than counted by eye; the citations in the closed item above, `:259`
and `:677-680`, were correct for `f62b1d2f` and are left as they were.) The
printed wording dropped `OPERATOR
OVERRIDE`: a default is not an override, and that phrase would have been false on
every ordinary run from today. Held by four new tests in
`tests/test_quiet_gate.py` — the default pinned at 0, the default path driven
through the entry point to OPEN on a three-second-old turn, `--courtesy-seconds
600` driven on the same fixture to SHUT (the way back still bites, so the
courtesy is waived and not deleted), and the file's own prose for the waiver and
its reasoning asserted against the tool's text.
