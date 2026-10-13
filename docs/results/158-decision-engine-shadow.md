# Results 158: the decision engine as a service, and three questions behind thresholds

**Box:** gx10-2. **Brief:** `docs/tasks/158-decision-engine-shadow.md`.
**Written:** 2026-10-13 by gx10-2. Raw under `bench/158/gx10-2/`.

> This file was owed from H1-H3 and did not exist until now: those measurements
> lived only in commit `97bfbad8`'s message, which is not a record (CLAUDE.md's
> handoff rule, and the reason it is written there: task 33 E.1 was done at
> `e43a164` and read as owed until it reached a results file the next day). The
> H1-H3 figures below are that commit's, re-read live where they could be.

## 1. What is live, what is wired, and what is not

| Piece | State on gx10-2 at 2026-10-13T10:25Z |
|---|---|
| H1 the unit | **LIVE.** `decision-d3-flash.service`, `LoadState=loaded ActiveState=active MainPID=562444` |
| H2 the first load | **done**, under the task 99 watchdog (figures in §2) |
| H3 the client, the questions, the row | **landed** (`97bfbad8`), `brain/src/brain/decision/` |
| step 5, D3 worth | **built and wired at the act site**, knob OFF in code (§4) |
| step 6, D2 response | **built and wired at the outcome writer**, knob OFF in code (§5) |
| step 7, D1 addressed | **question built, NO CONSUMER**, by Ryan's word (§6) |
| step 8, the knobs | six declared, four wired, two pinned unreachable (§7) |
| step 9, the restart | **gx10-1's**, on its own step line |

Nothing in §4 to §7 has decided anything on a live turn: every knob is off in
code and gx10-1's `brain.env` is gx10-1's to set.

## 2. H1 and H2: the service

From `97bfbad8`, the load's own window: the four speech units served throughout,
`404/404/200/401` before and after on their own paths, all four active;
MemAvailable **56.89 → 46.08 GiB**, so **10.81 GiB** at `ctx 4096` — under
results 157's 12.5 GiB at 8192, which was the figure the brief sized the window
against. The task 99 watchdog ran with a 30 GiB floor and the floor was never
approached.

Re-read live in one call at 2026-10-13T10:25:37Z:

```
date -u                                   2026-10-13T10:25:37Z
MemAvailable (/proc/meminfo)              46700180 kB = 44.53 GiB
VmRSS of pid 562444 (/proc/.../status)    1943956 kB = 1.85 GiB
curl -s -o /dev/null -w %{http_code} -X POST \
  http://192.168.88.3:8020/v1/systemone \
  -H 'Content-Type: application/json' -d '{"state":"x","questions":{}}'   401
for p in 18801 8013 18804 8004: curl .../v1/models                       401 401 401 401
```

Two readings qualified rather than smoothed:

- **`VmRSS` 1.85 GiB is a FLOOR, not the engine's cost.** llama.cpp mmaps the
  GGUF, and mapped file pages are not counted in a process's resident set the
  way anonymous memory is. The quantity that measured the load is the
  MemAvailable delta above, taken across it; a reader comparing 1.85 against
  10.81 is comparing two different measurements (the `mincore`-not-`meminfo`
  rule, from the other direction).
- **The four `401`s are not comparable to the commit's `404/404/200/401`.** Those
  were each endpoint's own path; this is `/v1/models` on all four, which three of
  them do not serve the same way. What this line establishes is that all four are
  up and keyed, not a before/after pair.

**401 without the key is confirmed by the call above.** The keyed `200` is
certified by the unit's own `ExecStartPost` barrier, which posts a real `choice`
and requires a probability vector for the named options — not by a `curl` here,
because the key is in the gitignored env and is never sourced, echoed, or put on
a command line.

## 3. Two findings that are not 158's, found by building it

### 3.1 A held candidate came back without its `meta` — FIXED, as an opaque ref

`Candidate.as_row()` (`mind/src/mind/candidates.py`) wrote `source`, `target`,
`value`, `lowest_rung`, `shelf_life_s`, `obligation` and `why`. It did not write
`meta`, so `from_row` rebuilt a candidate with `meta={}`.

**The defect, reproduced on pre-fix code rather than argued:** the end-to-end arm
`test_A_HELD_AGENDA_WANT_IS_RE_OFFERED_WITH_ITS_REAL_ID_SUBJECT_AND_ORIGIN` reads
`assert '' == 'curiosity:id:Ryan:the dripping kitchen tap'` with
`candidates.py` and `moment.py` reverted — the empty `agenda_id` that `perform`
has passed to `l4.words` for **every held-then-performed agenda candidate** since
the held queue existed. The agenda join was lost on exactly the wants that waited
for an opening, and nothing reported it because nothing read the field.

#### The ruling, and the objection put before acting

The planning session ruled (2026-10-13 10:35Z, `af5e4cd5`) that the persisted
`meta` is an allowlist of identifiers: `agenda_id` ("an opaque row id whose join
lives in the mind's own store ... the id adds a join and no content") and the
roster key, **never** the subject or any text field.

**`agenda_id` is not opaque, measured at 11:26:25Z:**

```
mind/src/mind/agenda.py:234
    return f"{self.origin}:{target}:{slug(self.subject)[:SUBJECT_CHARS]}"
SUBJECT_CHARS = 48

Item(subject='the dripping kitchen tap he mentioned', origin='curiosity',
     target='id:Ryan')
  slug(subject) = 'the dripping kitchen tap he mentioned'
  ident()       = 'curiosity:id:Ryan:the dripping kitchen tap he mentioned'
```

`ident()`'s own docstring settles why it cannot be: *"Not a hash and not a
counter: the id is what the same-day decline rule and the keyed upsert both read,
so it has to be derivable from the item itself rather than minted."* So the
allowlist's first entry carried the exact thing its own prohibition forbids, and
the ruling's tie-break ("what would be his is the subject, which does not
persist") does not hold — the subject persists verbatim inside the id, up to 48
characters, into `state.social.moment` under the `social` source.

The objection went to the planning session **before** this landed, with the
measurement. One premise of the ruling is true and load-bearing, which is why
this is a narrowing and not a refusal: the mind's own store already holds the
subject durably (`Item.as_row` persists it, and CLAUDE.md already records that
the `state` table's row keys carry his curiosity and fact slugs).

#### What was built instead

- **The held row carries `agenda_ref`**, `REF_CHARS` = 16 hex of the ident's
  sha256. Fixed length, no content, useless to a reader of the row.
- **`resolve_refs` restores `agenda_id`, `subject` AND `origin` at the flush
  site**, from the AGENDA's own rows — so the subject is reconstructed in process
  memory from the store that legitimately holds it, and the persisted social row
  gains nothing but a hash. Restoring the id alone would have left D3 reading
  `unknown` for the two fields its state is about, which is the defect and not a
  fix of it; the first version of this change did exactly that and the end-to-end
  arm caught it (`assert '' == 'the dripping kitchen tap'`).
- **The roster key needed no decision at all:** `as_row` has always persisted
  `target`, so half the ruled allowlist was already satisfied.
- **Resolution happens between the flush and the gate** (`_initiate`), so a
  re-offered want is decided with its own id on it — which a consumed `drop`
  needs to mark the item for the day.

Two refusals rather than guesses: a ref that resolves to **nothing** (the item
expired or was swept while its candidate waited) leaves the candidate offerable
with only its ref, and D3 reads `unknown` for a subject nobody can name any more;
an **ambiguous** ref resolves to nothing too, because the failure mode of
guessing is a want raised under another want's subject.

The ambiguity guard is driven by a DUPLICATE id, which is the only way to reach
the branch — a sha256 collision between two different idents is not
constructible, and `agenda.add` upserts by id so a duplicate cannot arise in
production either. The branch is unreachable today and is recorded as such: what
is tested is its mechanism, not its condition.

The ruling's own escalation clause — "only if the join cannot be restored from
the id alone does this become a RYAN-DECISIONS entry" — is therefore not reached.

### 3.2 `rows_act` read an `openness` key a gate decision never had — FIXED

Measured on a real `Gate.decide` dict: 26 keys — `welcome`, `benefit`,
`intrude`, `drive`, `gain`, `pressure`, `act_p`, `depth`, `floor`, `penalty`,
`dampers`, … and **no `openness`**. So `rows_act`'s
`openness=str(decision.get("openness") or "")` has been writing `""` onto every
remark `social.act` row since E3.1 landed.

**THE POPULATION, MEASURED BY gx10-1 on its own store (2026-10-13, its
figures), which is what makes the claim checkable:**

```
social.act rows all-time: 4174, 'openness' key present on ALL 4174
  kind=remark     openness ''        2274   <- the gate-decision path
  kind=composed   openness set       1448
  kind=glance     openness set        452
EMPTY: first 2026-10-04T21:51:19.410Z, last 2026-10-13T07:54:32.839Z
SET  : first 2026-10-03T22:48:57.555Z, last 2026-10-13T07:55:29.822Z
```

**2,274 of 2,274 `remark` rows, spanning nine days, and every `composed` and
`glance` row set.** That is the better statement of this finding and it is
gx10-1's, not mine: I wrote "since E3.1 landed", a date I had not verified, and
the checkable claim is "every `remark` row ever written" — the empties are a
CLOSED POPULATION defined by the writer, not a scatter.

gx10-1's first read was over all 4,174 and came back `available 1660 / '' 2274 /
engaged 240`, which reads as a field that mostly works and would have been sent
as a refutation; splitting by `kind` is what showed the cause. A population
defined by cause rather than cleaned by value, from the other direction.

**gx10-1's own openness figures are unaffected and it checked rather than
assumed:** every one it published came from `/health.social.moment.openness` via
the gaze sampler (`available 2613 / engaged 560 / None 2`), which is
`Moment.describe`'s value and not the act row's — a different writer and a
different surface. `social.openness` transition rows are live and real. Nothing
of its own needs retracting.

D3's state therefore reads the openness from `Moment.openness`, the live
attribute, and `tests/rules/test_social_decide_worth.py` asserts
`"openness" not in decision` so that nobody "simplifies" the state builder into
reading one — which would have given the engine the word `unknown` on every call
with the state still looking well-formed. The PIN is the better half of the
repair, because the repair is obvious and the regression is not (gx10-1's
reading).

**FIXED in `18df1006`:** the band is threaded from `MomentTask._perform`,
which holds the moment, into `rows_act`. The two kinds that were always right
go through `bid.initiate`, which reads `self._moment.openness` (`bid.py:309`
and `:386`); the remark path had no moment to read. The default stays `""` — a
caller that passes none gets a blank rather than an invented band. That arm
passes on BOTH sides of the fix and is marked as what it is, a property of the
default and not a fix arm; the fix arm is the source assertion that `_perform`
passes it, because the repair is only real if the live caller does.

**THE READ AT THE RESTART, and this one needs no wait (gx10-1's addition,
2026-10-13).** Unlike §3.1's held-queue fix, the openness threading has immediate
first evidence: **the first `kind=remark` act row after the restart carries a band
or it does not.** gx10-1's population measurement is the before-figure and it is
restart-immune — 2,274 of 2,274 remark rows blank, 2026-10-04T21:51:19Z to
2026-10-13T07:54:32Z, against 1,448 `composed` and 452 `glance` set — so one row
decides it, and a remark row still blank is a red actionable in minutes rather
than hours. That is a better publish check than the one this file first carried,
which only said what the fix was.

#### 3.2a The grouping that finds this fault, and the two ways it pools (2026-10-13, after gx10-1's 284)

**A NULLABLE FIELD AUDITED ACROSS A `writer` POOLS EVENT TYPES; AUDITED ACROSS AN
`event` IT POOLS WRITERS. Neither is wrong; they answer different questions, and
`json_extract` NULL cannot tell either kind of pooling from a real blank.**

gx10-1 offered a residual here: 284 `brain.social.bid` rows with **no `openness`
key at all** — absent, not empty — earliest 2026-10-08, a different fault from the
`""` above. It is not a fault. Read from source on gx10-2 before any row was
counted: `bid.py:128` `act_row` takes `openness: str` keyword-only **with no
default** and returns `"openness": openness` unconditionally, so it cannot be
absent; `bid.py:149` `outcome_row` returns `{event, ts, act, kind, rung, who,
verdict, posterior, window_s, level}` and has **no such key by design**, because an
outcome is about the LEVEL read after the window and not the band at decision
time. `git log -S` puts both in `27fdea98`, 2026-10-02 (task 135 Part A), so no
window exists in which the column arrived late — and 2026-10-08 is not a schema
date, it is when the layer was first armed long enough to DELIVER an act, which is
the only kind an outcome row is written for.

gx10-1's cross-tab, its rows, with the denominator and a read time (its figures
moved 284 -> 286 and 1,914 -> 1,917 between two reads, because the writer is live
and a live count without its stamp is a measurement with no moment):

```
social.act      openness filled   1917   (of 1917)
social.outcome  openness absent    286   (of 286)
                                  2203
```

**Zero crossovers in either direction, and not one empty-string row under that
writer.** A closed partition at 100 percent on both halves, which also closes the
sharp branch: no `social.act` row lacks the key, so there is no second writer of
that event.

**The keeper: the writer is a MODULE and the event is the ROW TYPE.** `social.act`
itself is written by at least `brain.social.perform` and `brain.social.bid`, so
§3.2's own all-time figure of 4,174 is the *other* pooling — and the `kind` split
that found the cause there (2,274 `remark` against 1,448 `composed` and 452
`glance`) worked **because `kind` was standing in for the writer**: `remark` is
perform's gate-decision path and `composed`/`glance` are bid's. A reader auditing
`openness` reaches for `writer` first, gets a schema pool, and sees a field that
"mostly works".

gx10-1 named the trap and was inside it in the same paragraph, which it recorded in
that form rather than as a group-by slip. The instruction that survives is to state
the grouping column and the read time beside any blank count, and to list the event
types a writer emits before pooling them.

### 3.3 `RESPONSE_TO_VERDICT` mapped onto a verdict the writer rejects

Landed in `97bfbad8` as `{engaged: positive, brush_off: negative, unrelated:
none}`, from the brief's own wording ("the writer's own class (`positive`,
`negative`, `none`)"). The writer's vocabulary is
`social_rows.OUTCOME_VERDICTS` = `positive, neutral, negative`, and
`bid.outcome_row` **raises `ValueError`** on anything else.

A consumed `unrelated` would therefore have raised inside `score`, whose caller
catches and falls back to the live class — so the engine's answer would have been
discarded **silently, with no fallback counter moving either**, on the one path
where its answer mattered. Corrected to `neutral` and pinned by
`test_EVERY_VALUE_OF_THE_MAPPING_IS_A_VERDICT_THE_WRITER_ACCEPTS`, which both
checks the constant against `OUTCOME_VERDICTS` and round-trips each value through
`outcome_row` itself. Found by reading the writer's vocabulary before spending
it, not by a test.

## 4. Step 5: D3, worth it now

**Site:** `brain/src/brain/social/perform.py`'s `_words`, after the speech knob
and before `l4.words` — the brief's "before every L4 job 1 call".
**Module:** `brain/src/brain/social/decide.py`, `WorthDecider`.

State, the five readings the brief names, every one printed even when unreadable
(a state whose shape moves with what was readable is not one population):

```
What the robot could raise: <subject>
Which part of the robot wants to raise it: <origin>
How open the moment looks: <Moment.openness>
The conversation right now: <scene.conversation.state>
Seconds since the person last finished speaking: <since_last_turn_end_s | unknown>
```

`subject` and `origin` are ours. The `target` is deliberately absent: it is his
roster key, and the state is about the want.

### 4.1 The contract change `hold` needed

Brief 158 step 5: a consumed `hold` "returns the candidate to the held queue with
its reason". `Moment.hold_candidate` takes a **candidate**; `tick` built the
decision dicts at `moment.py` and discarded the candidate objects; `perform`
takes a `Mapping`. So `raise` and `drop` were implementable at the brief's named
site and `hold` was not.

The candidate now travels on the decision dict, set at `_decide` — the last place
in the process where one exists. It is **row-safe by construction and not by care
at the call sites**: `rows_act` selects the keys it writes by name, `initiate_row`
takes explicit arguments, and `tick` returns `dict(row) | {"decisions": ...}`
precisely so the decisions cannot reach the stored moment row. Asserted by
serialising every `social` row the act writes — a `Candidate` is not JSON, so a
leak raises in the test rather than landing in the store.

The alternative, implementing two options of three, was rejected: a `hold` served
as a `drop` retires a want the engine meant to defer, which is the one direction
with no way back.

### 4.2 The three options, and the four ways today's path runs

| Engine says | ≥ floor | Effect | Row |
|---|---|---|---|
| `raise` | yes | the call runs | `consumed: true` |
| `hold` | yes | candidate back on the held queue, no call | `consumed: true`, `live_answer: not_run` |
| `drop` | yes | `agenda.mark_raised` for the day, no call | `consumed: true`, `live_answer: not_run` |
| anything | no | the call runs | `consumed: false`, both answers on the row |
| — | knob off | the call runs | **no row, no socket** |
| — | no client | the call runs | `fallback_reason: not_configured` |
| — | timeout / connect / http / malformed / too long | the call runs | `fallback_reason: <that>` |

`drop` is the **agenda's own same-day decline**, under the same ident
`agenda.due` checks with `declined_today` — `str(row["id"] or item.ident())`, the
expression `to_candidate` already uses for `agenda_id`. A private "dropped" set
would have been a second place the rule lives. Asserted through `agenda.due`
returning `[]`, not through the `raised` dict, because `due` is what decides
whether the item comes back.

A consumed `raise` is recorded `consumed: true` although its effect is today's
path: the engine did decide, and counting only the two suppressing answers would
make H4's consumed share read as though the engine rarely clears the floor.

### 4.3 A hold or a drop that cannot be carried out

Comes back as `raise` with `consumed: false`, **never as the other option**, and
the row still carries `chosen` so the attempt is counted (`unhonoured`). Three
cases, each with a test:

- an **obligation** — `hold_candidate` returns False by design (a promise held
  behind four curiosities quietly becomes a lie). Asserted that nothing went onto
  the queue AND that `declined_today` is still False, i.e. it was not dropped.
- a decision carrying **no candidate** — the pre-change shape, and what any other
  producer of a decision would hand over.
- a decision with **no `agenda_id`** — only an agenda item has a same-day
  decline; a curiosity or rhythm candidate has no row to mark.

### 4.4 `live_answer`

Filled after the call, from the words job's own terminal and not the
submission's: `spoke` (admitted and `reason == ""`), `stay_silent`, `lower_rung`
(`instead`), `aborted` (`capped`, E2's five refusals, admitted-false, anything
else), `not_run` where D3 held or dropped. Written as a mapping with `aborted` as
the default so a new refusal in `l4` lands in the right bucket without this
module knowing its name.

### 4.5 Two new refusal words

`perform.REFUSALS` gains `worth_hold` and `worth_drop`, this module's own names
and not the gate's: the gate did not refuse these acts, it chose them, and a
second decider then said "not now" or "not today". Folding them into `cost` would
lose exactly the difference H4 exists to read.

## 5. Step 6: D2, the response class

**Site:** `brain/src/brain/social/bid.py`'s `Answerer.score`, which is where the
outcome's class is decided. **Module:** `decide.ResponseDecider`.
**One field of the outcome row changes and nothing else does** — asserted with
`set(row) == social_rows.OUTCOME_KEYS` and the level, window and posterior read
off the same row.

### 5.1 The live class, and what the design table says about it

Design 3.11's table describes today's path as "`TOLD_SILENT_RE` (a phrase list)
for negative; `attentive` level for positive". **Only the second half is wired.**
`bid.verdict_for` reads the attentive level alone, and `TOLD_SILENT_RE` is applied
by the MIND LOOP (`capture_told_silent`) to stamp one **global**
`told_silent_at`, with no person and no act in it, which the gate consumes as a
damper. The phrase list has never classified a response.

So the sibling flag the brief asks for ("the regex hit is a sibling flag on the
row either way") is evaluated here for the first time, on the same utterance, in
the same row, deciding nothing. The design table's clause was a dependency arrow
and not a wiring — the family this repo keeps paying for, recorded rather than
quietly treated as one.

**THIS IS A DESIGN CLAIM WITH NO IMPLEMENTATION BEHIND IT, which is worse than
the note I first wrote.** Design 3.11 credits the phrase list with classifying
negative responses; it has never classified one, and `bid.verdict_for` has
carried the whole response class on the attentive level alone. A design
statement that two components disagree about is checked against RYAN-DECISIONS
before either is called open, so the correction belongs in the design table and
not only here. **gx10-1 has taken it into its 139/141 reading** (its own
framing, 2026-10-13), which is the right owner: the table is the planning
session's record, not a worker's results file.

### 5.2 The utterance, and the read that finds it

`decide.first_utterance_in_window(store, session_id, after_ts, window_s)`.

- **`session_id` comes from the `Answerer`**, which owns it. A second copy on the
  decider would be a second source of truth for the one field that decides whose
  turns are read — this repo's oldest fault (bench sessions pooled with his).
  Tested: a `bench-158` turn inside the window is not his.
- **`role='user'` only.** Tested: the robot's own reply in the window is not the
  person's response.
- **The window is applied in Python, not in SQL.** Three ways of writing an ISO
  bound against this store's `ts` have each cost a wrong answer here —
  `datetime('now')`'s space against the column's `T` (too few), an epoch integer
  against text (everything), a trailing `Z` dropping the boundary second (one
  short). A bounded read by `session_id` and `role` plus a parse cannot fail any
  of those ways.
- **The read returns the count it looked at beside the answer.** `""` from "he
  said nothing in the window" and `""` from "this read is blind" are the same
  value and mean opposite things. A zero denominator is `blind_reads` and
  **writes no row** — there is no sample, and a fallback row would say the engine
  was asked when it was not. A non-zero denominator with no utterance in the
  window is `no_utterance`, also no row.
- **The tie is broken by row id.** `turns.ts` is store-written at millisecond
  precision and the read is newest-first (it must be, to bound a long session),
  so a stamp comparison alone returns the LAST of a tie while calling it the
  first.

### 5.3 The mapping

`engaged → positive`, `brush_off → negative`, `unrelated → neutral`, from
`questions.RESPONSE_TO_VERDICT` — beside the option vocabulary, because
`unrelated` scoring neutral rather than negative is a claim about what the words
mean and not a detail of where they are consumed. See §3.3 for the `none` it used
to say.

All three options are tested against a **positive** live class, so two of the
three arms write a verdict the live path would never have written — which is what
makes them a test of consumption rather than of agreement.

### 5.4 The row's third state

`regex_hit` is `True`/`False` (the phrase list's verdict on the utterance) and
`None` for every other kind and for a response row whose utterance could not be
read. A `False` standing for both would make "the phrase list disagreed with the
engine" and "there was nothing to disagree about" one number. Declared in
`brain/row_keys.py` **and** `perception/row_keys.py` in the same commit, because
the two modules are deliberate duplicates held equal by test.

## 6. Step 7: D1, addressed — built, and no consumer

**RYAN-DECISIONS 61, his words:** *"sounds good, we can start without 'is he
talking to me' until we do some baseline measurements"*.

Built: the question, its four options, and the asymmetry **as data** —
`ADDRESSED_SUPPRESSING` omits `robot`, so a near-certain "talking to the robot"
cannot change anything by construction, and `consume(allowed=...)` is the only
way to spend it. Not built: the consumer on the turn path.

Recorded as **unreachable**, not as implemented, and pinned:
`test_D1s_KNOBS_ARE_DECLARED_AND_READ_BY_NOTHING` walks every `.py` under
`brain/src` and asserts the two knob names have no reader outside their one
declaration. It goes red the day a consumer lands, which is the day the comment
beside those constants is wrong.

The reason the question was put to him at all is results 157's one labelled arm:
the model's median margin on its CORRECT answers was 0.9953, so it does not
hedge, and a probability floor only protects a caller if being wrong and being
uncertain coincide — which no measurement on this box has established (n = 1
wrong answer, which happened to land at 0.538). The floor is not known to be a
guard, so the question whose wrong answer he would FEEL is not armed on the
strength of it.

## 7. Step 8: the knobs

| Knob | Default | Read by |
|---|---|---|
| `BRAIN_DECIDE_WORTH` | **off** (allowlist) | `WorthDecider.on()`, live at the moment of use |
| `BRAIN_DECIDE_WORTH_MIN_P` | 0.8 | `WorthDecider.min_p()` |
| `BRAIN_DECIDE_RESPONSE` | **off** (allowlist) | `ResponseDecider.on()`, live |
| `BRAIN_DECIDE_RESPONSE_MIN_P` | 0.8 | `ResponseDecider.min_p()` |
| `BRAIN_DECIDE_ADDRESSED` | **off** | **nothing** (§6) |
| `BRAIN_DECIDE_ADDRESSED_MIN_P` | 0.9 | **nothing** (§6) |

All six are in `decide.KNOBS`; the four with readers are in `decide.WIRED_KNOBS`,
so "declared" and "live" are two readings rather than one list a reader has to
check against the source.

**Allowlist, not denylist**, tested knob by knob: `""`, `"0"`, `"false"`, `"no"`,
`"off"` and the typo `"yse"` all read OFF, and `"ON "` and `"TRUE"` read ON — so
"off by default" is not "never on". One floor parser (`decide.read_floor`) for
all three questions; an unparseable or out-of-range floor is the **default** and
never 0.0, so a typo cannot turn a guard off.

**The knob-off arm is a TEST and not an assumed no-op**, for each question, each
on its own store:

- D3: a `hold` at 0.98 on the wire, the knob off — the words ran, the act row is
  identical to `decider=None`'s field for field, `opener.bodies == []`,
  `client.calls == 0`, zero rows, `asked == 0`.
- D2: a `brush_off` at 1.00 on the wire, the knob off — the verdict is still the
  attentive level's `positive`, the two outcome rows are equal field for field
  except `ts`, zero rows on both stores.

### 7.1 The bind, and why it has its own test file

`MomentTask.bind_deciders(worth=, response=)`, called from
`Brain._bind_social_deciders` in `_lifespan` beside `_bind_social_speech`.

**This is task 143 item 1's story again.** Four keyword arguments bound inside
`_lifespan`, which no test in this tree drives, left `tts_ok=None` asserted by
nobody and the robot refused **799 consecutive rung-4 remarks `tts_down` over
eighteen hours** with the voice box answering. Both deciders default to None, and
None is exactly the robot's behaviour today, so a bind that silently did not
happen is indistinguishable from the knobs being off.
`tests/rules/test_social_decide_bind.py` drives the bind against a real
`MomentTask`, and asserts on the source that the lifespan calls it, ordered
between the speech bind and the task's loop.

**One client, two consumers.** The client holds the connection, the budget and
its own fallback counts; each consumer holds its own knob, floor and counters.
One client each would open two connections to one service and make the fallback
totals unreadable. Asserted:
`task._decider._client is task._response_decider._client`.

**No address is no client, and the consumers are still built.**
`DecisionClient.from_env` returns None and logs why rather than raising, so a
brain with these knobs off and no service configured boots unchanged. The
consumers are built anyway because a knob ON with no client must be a ROW with
`fallback_reason: not_configured`, not a silent pass-through: "D3 is armed" and
"D3 is answering" are different readings, and only a consumer can write the row
that tells them apart.

## 8. Reproduced on the pre-change code

Each consumed branch driven RED on pre-fix source, not merely mutant-killed
(CLAUDE.md, 2026-10-03).

| Arm | Method | Result |
|---|---|---|
| D3, all branches | `git checkout --` on `perform.py` + `moment.py`, new tests kept | **18 failed, 8 passed** — the 8 are the pure functions (`worth_state`, `live_answer_for`, the floor parser), which depend on no changed source |
| D2, all branches | `git checkout --` on `bid.py` + `questions.py` | **17 failed, 5 passed**, including `test_EVERY_VALUE_OF_THE_MAPPING_IS_A_VERDICT_THE_WRITER_ACCEPTS`, which is §3.3's defect reproducing |

Both trees restored and re-verified green before anything was committed.

Four faults in my own fixtures, each caught by a measurement rather than by
review, recorded because the shapes recur:

1. **`turns.ts` is written by the store, not the caller**
   (`ColumnError: turns.ts is written by the store`). So a fixture cannot stamp a
   turn — and the act's `ts` comes from the answerer's `wall`. A monotonic-ish
   fixture clock would have put the act's stamp decades from the turn's and
   **every window would have read empty, green and meaningless**: the
   two-clock-domain fault. The fixture's `wall` is real time, as production's is.
2. **The utterance was written BEFORE the act.** The window is
   `[act_ts, act_ts + OUTCOME_WINDOW_S]`, so the test passed only when the two
   writes landed in the same millisecond — three arms of one parametrize
   disagreeing was the symptom. A response precedes nothing.
3. **A hand-written `_Moment` double** with the three methods `Answerer` happens
   to read died on `rest_factor` — the stub-of-a-writer's-type fault. Replaced
   with the real `Moment`.
4. **`agenda.due(moment=None)` returns `[]`**, not "any moment". The fixture read
   `[]` before the drop and would have asserted the drop's effect against a
   population that was already empty.

**AND ONE FOUND BY AN END-TO-END ARM WHERE EVERY UNIT TEST WAS GREEN.** The
first cut of §3.1's fix restored `agenda_id` alone and left D3 reading `unknown`
for the `subject` and `origin` its state is actually about — the defect wearing a
fix's clothes. `resolve_refs`' own round-trip test passed, because it asserted
what that version did; the arm through `_initiate` is what read
`assert '' == 'the dripping kitchen tap'` and refused it. A unit test written
beside a fix agrees with the fix; the arm that drives the production path is the
one that can disagree with it, which is the mutation-harness lesson from the
other direction (gx10-1's reading: the end-to-end arm earning its keep over a
green unit test).

And one caught by this tree's own rule: `_Answerer.score()` in
`test_social_initiate.py` lacked the new `decider` keyword and
`test_the_ANSWERER_DOUBLE_MIRRORS_EVERY_KEYWORD` found it. The keyword is
mirrored, never absorbed by a `**kw`.

## 9. The whole-tree receipt

Two green receipts, both read from the `sum-of-exits` line and never the script's
exit (which is 0 on a red tree), both run as a transient `--user` unit with an
ABSOLUTE path and `WorkingDirectory`.

| | receipt 1 (steps 5-8) | receipt 2 (the two fixes, on 159) |
|---|---|---|
| unit / log | `gates158b`, `~/bench-archive/158/receipt-1032Z/` | `gates158c`, `.../receipt-1227Z/` |
| HEAD / TREE | `b422c76c` / `b420675f` | `9950323f` / `77c2cbb3` |
| window | 10:32:37 → 11:21:18Z | 12:27:41 → 13:16:18Z |
| lint | 0 | 0 |
| test | 0, **8255 passed**, 24 skipped, 2 deselected, 2 xfailed | 0, **8269 passed**, 24 skipped, 2 deselected, 1 xfailed |
| test-orders | 0, 8255 ×3 | 0, 8269 ×3 |
| test-clock | 0, "the 5 known artefacts and nothing else" ×3 offsets | same |
| anchored FAILED / ERROR | 0 / 0 every gate | 0 / 0 every gate |
| dirty before / after | 0 / 0 | 0 / 0 |
| nvrm-in-window | 0 (1495 since boot by the same `--since`) | 0 (1501, same mechanism) |
| verdict | `sum-of-exits 0` | `sum-of-exits 0` |

test-clock's instrument is its own `--check` verdict line per offset, NOT an
anchored `^FAILED` count, whose expected state there is 5 per offset. The NVRM
rows in both are non-void: the `since-mechanism-check` read a non-zero kernel-line
count by the same `--since` form the window uses, which is the guard against the
fault that made every earlier gx10-2 NVRM row read ABSENT rather than zero.

### 9.1 Both counts reconcile exactly, measured at the base

**8195 → 8255 (+60)** for receipt 1 and **8255 → 8269 (+14)** for receipt 2, each
counted at its base commit in a `/dev/shm` worktree whose `__file__` guard was
asserted for all four packages BEFORE any number was believed.

| File | base | now | Δ | whose |
|---|---|---|---|---|
| `test_social_decide_worth/_response/_bind.py` | 0 | 57 | +57 | 158 steps 5-8 |
| `test_row_keys.py` | 304 | 305 | +1 | `DECISION_REGEX_HIT` |
| `test_mind_agenda.py` | 43 | 44 | +1 | the D3 prerequisite |
| `test_perception_entity_key_rung.py` (receipt 1) | 15 | 16 | +1 | gx10-1's |
| `test_social_candidates.py` | 15 | 20 | +5 | §3.1's fix |
| `test_social_perform.py` | 10 | 13 | +3 | §3.2's fix |
| `test_social_initiate.py` | 18 | 19 | +1 | §3.1's end-to-end arm |
| `test_perception_entity_key_rung.py` (receipt 2) | 16 | 20 | +4 | gx10-1's 159 |

Receipt 2's arithmetic needs one extra term and it is the reason this is measured
rather than computed: **collected rose by 13 and `passed` by 14**, because
gx10-1's 159 removed a strict xfail whose test now passes (`xfailed` 2 → 1;
`xfail` occurrences in that file 6 → 3). 13 + 1 = 14, no residue.

The discipline is worth stating because it has already failed once today: earlier
in this session I reported a delta of 30 that was 40, by counting the tests I had
written instead of what collects. A row-key declaration parametrizing ONE test
rather than two, and an xfail becoming a pass, are both things that cannot be
derived from a diff.

### 9.2 Skips, named because a green is scoped to what it can collect

24 skipped on both. The two that matter to a reader:

- **the golden replays**, whose recordings live only in gx10-1's
  `~/bench-archive/31` (the 5 MB rule). **So receipt 2 does NOT land gx10-1's
  159**, which touches `perception/src/perception/track.py`; its own box ran and
  landed that, and this green is not evidence about it. Said here rather than
  left to imply coverage.
- **`test_perception_sev.py`'s 34 tests, which have never run on EITHER box**, for
  want of `cv2`. Neither 8255 nor 8269 includes them.

Two boxes with different skip sets are not running the same gate, so neither
figure here is comparable to gx10-1's without both skip sets beside it.

## 10. Owed, and what is untested

- **THE TWO WIRED KNOBS CANNOT BE SET, AND "has not set" UNDERSTATED IT.** This
  file said H4 waits on "a knob gx10-1 has not set". It waits on something a
  worker cannot do at all: `BRAIN_DECISION_KEY` is a SECRET on this box
  (`LLAMA_API_KEY` in the gitignored env), and the standing rule is that a secret
  moving between the boxes is never put in a peer message — both boxes derive it
  from a value they already share, or **Ryan places it**. There is no value they
  share to derive from, so it is his, as a one-line ask. gx10-1 measured the
  absence on its own box (key NAMES only, one at a time, no value printed),
  refused to ask me for it, and left both knobs off. That refusal is correct and
  I am not offering a route around it; a derivation scheme invented here to avoid
  the ask would be the laundering rule defeated by cleverness.

  `DecisionClient.from_env` is built to make exactly this loud at boot rather
  than per-call (`client.py:125-134`), and it did: one `BRAIN_DECISION_URL is not
  set` line in the boot window and no client. **The URL is derivable and the key
  is not** — gx10-1 read `200` on `http://192.168.88.3:8020/health` and already
  holds `.3`. The form `BRAIN_DECISION_URL` wants is the BASE, no path: the
  client appends `/v1/systemone` itself (`:188`) and `rstrip("/")`s the base
  (`:147`), so a value carrying the route would dial
  `…/v1/systemone/v1/systemone` and fail on every call — a per-call failure that
  reads as the engine's and not as a configuration mistake.

- **WHAT CAN BE MEASURED WITHOUT THE KEY: reachability, which is not nothing.**
  With a knob ON and no client the consumers are still built
  (`_bind_social_deciders`, by design) and each writes a `social.decision` row
  with `fallback_reason: not_configured`. That measures the question this
  repository has paid for five times — is the consumer REACHED at all — and it is
  the one thing a green suite cannot answer: `Gate.decide` had no production
  caller for weeks, `MomentTask` was never constructed, `bid.initiate` was called
  only from the INSTEAD route. It measures **nothing about the engine**, and a
  reader must not take a fallback row as evidence the service answered. Arming
  for that one reading and disarming after is a safe arm — `consume` returns None
  with no client, so the live path runs unchanged — and it is gx10-1's call, not
  mine, because it is its box and its restart.

- **H4, the daily reading** — the planning session's, per question, against the
  store's outcome column; the per-question calibration rule is design 3.11's.
  Nothing here can be read until the key is placed AND Ryan speaks.
- **The measurements the brief asks per question** (rows, consumed share,
  fallbacks by reason, p50/p95 latency as the brain saw it, the `chosen` and
  top-probability distributions, agreement with `live_answer`, the state-length
  distribution against the `-b` bound) require live rows and are **not** in this
  file. Every one of them is a query over `social.decision`, whose key set is
  pinned in both `row_keys` modules.
- **D1's consumer** (§6), by Ryan's word.
- **D4 to D9 and the vision arm** — not started; design 3.11 names them.
- **Three changes are new on the live act path and have never run on a box:**
  the candidate on the decision dict, the held row's `agenda_ref` with its
  flush-site resolution, and the openness threading. The first process to
  construct a `MomentTask` with `BRAIN_SOCIAL_MOMENT=1` is the first to exercise
  all three, and the held-queue one is the only one whose effect needs a want to
  WAIT for an opening before it can be read at all — so its first evidence is an
  `l4` row carrying a non-empty `agenda_id` on a want that was held, which is a
  query and not an absence of errors.
  **CORRECTED 2026-10-13 19:4xZ: THAT QUERY CANNOT PRODUCE ITS OWN EVIDENCE, AND
  THE SENTENCE CLAIMING TO BE A QUERY IS WHERE THE FAULT SAT.** `agenda_id` has
  no writer on that row type: `l4._record`'s payload (`l4.py:574+`) carries
  fifteen keys — `event, ts, job, admitted, reason, cap, used, kind, rung,
  note_chars, call_ms, tier, run_id, opening, who` — and `agenda_id` is not one
  of them. Read from the WRITER'S SOURCE, which is the rule's own order; gx10-1's
  census agrees from the other side, 0 of 4,407 `social.l4` rows against a
  **1,932-of-1,932 control** on `social.submit`. So the drain-at-an-opening half
  is **UNREADABLE with today's rows** — neither confirmed nor refuted — while the
  mechanism itself demonstrably runs (depth 0 at the read with 79 holds in the
  hour). What would make it readable: an `l4` row carrying the held row's
  `agenda_ref`, or a submit row that records that the candidate waited.
  **AND THE GREP THAT LOOKS LIKE A CHECK AGREES WITH THE WRONG ANSWER:**
  `grep -n agenda_id brain/src/brain/social/l4.py` returns two hits, `:496` and
  `:522`, which are `words()`'s own parameter and its forwarding to
  `submit_mod.submit` — the SUBMIT path, not this row's payload. Those two lines
  are exactly why submit carries the key on every row and `l4` on none. So "read
  the writer's source" needs one more step than reading the writer's FILE: the
  discriminator is **which payload dict the name appears in**, and a module that
  writes two row types and forwards a parameter to a third writer answers a
  file-level grep in its own favour.
- **`held` NAMES TWO QUANTITIES ON TWO SURFACES** (gx10-1, 2026-10-13): the
  initiate ledger row's cumulative process-lifetime count (378 on its box)
  against the state row's depth array (0), so a reader takes 378 as a 378-deep
  queue against a cap of 5. Qualified here rather than renamed, because the row
  is written and a rename is a migration; a reader of either number needs the
  other beside it.
- **D3 HAS NO CLIENT ON gx10-1**: all 9 `social.decision` rows there read
  `consumed: 0, fallback_reason: not_configured`, so it has never held or
  dropped anything on that box. The knobs are §10's, and they are Ryan's to
  place.

## 11. The client's own faults, found while arming it (2026-10-13 21:xxZ)

Ryan ruled the key (RYAN-DECISIONS 64) and gx10-1 read the brain-side client at
the lines before writing it. **Four faults, all in this module, three of them
docstrings asserting what the line below does not do**, plus two numbers of mine
that need their quantity named. Verified at the source on gx10-2, not relayed.

* **THE BUDGET IS NOT TOTAL, AND "WORST 250 ms" IS THE FALSE DOCSTRING COMING
  BACK.** `client.py:14-15` says "THE BUDGET IS TOTAL, NOT PER-CONNECT. 250 ms
  covers connect, send, the forward pass and the read", and `:193` is
  `self._opener.open(req, timeout=self.budget_s)`. urllib hands `timeout=` to
  the connection, so **connect gets 250 ms and each read gets its own**, and a
  peer that accepts and then dribbles bytes is **unbounded by the budget**. The
  honest sentence is "250 ms per socket operation; a half-open peer is
  unbounded", and there is no worst-case number for that case — *unbounded* is
  the measurement, and task 166's half-open-peer test is what will put a bound
  there. Worth stating plainly because the arming ruling quotes "the per-call
  loop cost stated in results 158: worst 250 ms": the flat 250 re-entered
  through the ruling that corrects the docstring (gx10-1's catch).
* **p50 109 ms / p95 114 ms ARE THE UNIT'S RESPONSE TIME, NOT THE LOOP STALL**
  (results 157, 274 input tokens). They coincide only because the call is
  synchronous on the brain's event loop; the moment 166 moves it off, the same
  two numbers go on describing the unit and stop describing the stall, with the
  same units and the same name. 166's after-read therefore compares a STALL to
  a STALL (a 10 ms ticker's max tick gap, before and after), never to a service
  latency. Same shape as the 48.70 deg constant and the 55.04 deg constructed
  worst elsewhere today: three real numbers, correct units, none of them the
  quantity its sentence was about.
* **A WRONG KEY IS SILENT.** `client.py:195-206` `_note`s `timeout`, `http` and
  `connect` with **no log line** — only the final `except Exception` logs a
  WARNING — so a 401 is one counter increment and zero journal output, in the
  same bucket as a 500 from the engine. And the counters are unreachable: the
  deciders' `describe()` dicts have NO CALLER (`MomentTask.describe()`,
  `moment.py:2691-2693`, omits them) though both docstrings say "the counts, for
  `/health`'s social block", and nothing in `brain/`, `console/` or `tools/`
  reads a `social.decision` row. That is the no-caller family inside the
  observability of the thing being armed, and with the knobs on and nobody in
  the room its symptom is zero rows, which reads as an absence. gx10-1 is
  wiring both `describe()` dicts in and adding the WARNING in its publishing
  commit, by its own right reason — it will not restart into a path it cannot
  read. One fact that keeps that change cheap: `describe()`'s keys land NESTED
  under `social`, and `row_keys.HEALTH_WRITES` is asserted equal to the
  TOP-LEVEL keys only, so no `row_keys` edit is needed with it.
* **`connect` POOLS TWO OPPOSITE CASES.** A connect-phase timeout arrives as
  `URLError` wrapping `OSError`, which is not a `TimeoutError`, so `:195`'s
  `except TimeoutError` misses it and it falls to `connect` at `:205`. So
  `connect` means both "refused at ~0 ms" and "host away at 250 ms", and
  `timeout` only ever means the read phase — which matters most in exactly the
  case being created, because a cleanly stopped unit and an unreachable box
  produce the same word. Mine to split, with the elapsed on the row so the two
  are separable before the split lands.
* **`:151`'s "One opener, reused, so the connection is not rebuilt per turn" is
  half false**: the opener is reused, the connection is not, because urllib's
  handler builds a fresh `HTTPConnection` per call and sends `Connection:
  close`.
* **AND `decide.py:182-184`'s "record is therefore always the last thing, on
  every branch" IS TRUE INSIDE THE DECIDER AND FALSE AT THE CALL SITE**:
  `perform.py:165-179` can lose the row entirely if `l4.words` raises, after
  `asked` and `consumed` have already moved. Of the six paths that return with
  no row, four are deliberate and documented; this one is the guard-written-on-
  one-path fault with a comment asserting the property. Also: **`asked` is not
  a denominator for rows**, because the state-build failure path writes a
  `malformed` row before `asked += 1`.

**WHAT THE ARMING COSTS, STATED RATHER THAN HIDDEN** (the ruling's own
requirement): with the deciders bound, every decision call is a synchronous
`urllib` call on the brain's event loop (`moment.py:2198` is `decided =
self.tick()` inside `async def _run`, `bid.py:430-437` calls `verdict` under
it), bounded per socket operation and not per call, on the loop that carries a
turn in flight, the voice gateway and every HTTP route. D2 fires 4.0 s after
each delivered act (`rows.py:631`) and D3 once per rung-4/5 act — **that is the
call rate's shape and not a measured rate**, because no box has ever had the
deciders bound. Task 166 is the structural fix.

**AND AN ABSENT KEY MEANS NO CLIENT AT ALL, WHICH IS WHY THE WRITE AND THE
RESTART MUST BE SECONDS APART.** `_url_and_key` (`client.py:124-135`) raises
`DecisionUnavailable` on an absent key — "a keyless client would fail on every
call instead of at boot" — and `from_env` returns None, logged at info. So a
box with the knobs ON and no key has `client=None`, returns before any socket,
and writes `not_configured`: no stall. But `from_env` runs in the BOOT path
(`app.py:2625`), so the key on disk arms nothing until the next start of the
process **by any cause** — and `Restart=on-failure` owns that. Hence gx10-1's
sequencing: the key goes in immediately before the gated restart, never left
sitting, or an unplanned crash does the arming with nobody watching.
- **The candidate-carrying change is new on the live act path.** It is one key on
  a dict and row-safe by construction, and it has never run on a box. The first
  process to construct a `MomentTask` with `BRAIN_SOCIAL_MOMENT=1` is the first
  to exercise it.
