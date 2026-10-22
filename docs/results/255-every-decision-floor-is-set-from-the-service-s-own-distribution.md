# 255: every decision floor is set from the service's own distribution, and `addressed` is asked

Box: **gx10-2** (`brain/decision/questions.py`, `brain/turn/gates.py`,
`brain/app.py`, `brain/row_keys.py`; gx10-1 runs step 2's held-out measurement
and publishes). Brief:
`docs/tasks/255-every-decision-floor-is-set-from-the-service-s-own-distribution.md`.
Serves `docs/architecture/personality.md` **section 2.5** (the addressed
classification) and **section 3.3** (the decision engine's four questions).

**Steps 0 and 1 are in the tree. Steps 2, 3, 4 and 6 are OWED and blocked on a
measurement this box cannot take**, which is not a scheduling accident: the
decision service runs on gx10-2 and a gx10-2 receipt window is a hard
exclusion, so the held-out run is gx10-1's by the brief's own words. §4 says
exactly what is owed and to whom.

**No audit row is moved by this push.** The 2.5 row's correction landed with
brief 255 itself (`6a17cdee`); step 1 adds an ASK and no consumer, so nothing
the robot does has changed and there is nothing yet to mark LIVE.

---

## 1. Step 0: the premises, and the two that do not hold as written

### 1.1 `addressed` has no consumer BY DESIGN, and the brief's question is answered at the source

The brief asks "why `addressed` is never asked: the caller 158 built, whether
it is wired on the voice path or sits behind a knob or a constructor nobody
calls". None of those. **There is no caller at all, and that is written down as
a decision rather than left as a gap.** `brain/social/decide.py` declares the
two knob names under a comment whose first line is "**THESE TWO NAMES HAVE NO
READER AND THAT IS DELIBERATE**", citing RYAN-DECISIONS 61 in his words:

> "sounds good, we can start without 'is he talking to me' until we do some
> baseline measurements"

and `tests/rules/test_social_decide_bind.py` carried a pin asserting that
nothing in `brain/src` read either name -- written, in its own words, to go red
"the day a consumer lands, which is the day the comment beside those constants
is wrong".

So the 2.5 audit row 158 wrote ("it classifies and writes rows on the robot")
overstated, which brief 255 already corrected. What it overstated was not an
oversight: **the absence was Ryan-ruled, and the thing his ruling waited on is
the thing that never happened.** `addressed` has been asked zero times on
either box, so the baseline measurement he gated it on does not exist, and the
floor standing against the question was therefore never set from one.

**Step 1 discharges 61 rather than crossing it.** The shadow ask IS the
baseline measurement. Nothing consumes the answer, so the robot still replies
to every turn exactly as it did before his ruling; what changes is that the
distribution begins to exist.

### 1.2 `decide.py:340` is STRUCTURALLY EXCLUDED as a cause of the `worth` zeros

Results 253 left this unsettled and the brief asks for it: does
`decide.py:340`'s `replace(consulted, action=WORTH_RAISE, consumed=False)`
force the 598 `worth` zeros independently of the floor?

It cannot. The two paths are mutually exclusive by construction, not merely
unlikely:

* `consume(answer, min_p=floor)` at `decide.py:299` is the only gate. Below the
  floor it returns None, and `:305-309` returns `Consulted(action=WORTH_RAISE,
  consumed=False)` **at once** -- `apply()` is never entered.
* `:340`'s rewrite is inside `apply()`, on the unhonoured path, and is reached
  only for `WORTH_HOLD` or `WORTH_DROP`. Both require `consume` to have
  returned a chosen option, which requires clearing the floor.

Every one of the 598 rows reads `consumed: false`. A row that reached `:340`
would have had to clear 0.8 first, and gx10-1's maximum `top_p` over the whole
`worth` population is 0.7088. **The floor explains all 598; the unhonoured path
explains none.** This is recorded as a premise that does not reproduce, per the
brief's step 0.

### 1.3 The floors came from a BINARY question, and that is the fault

Results 253 §7.1 first said the floor had "no measured source at either end".
**That was wrong and was corrected on origin at `20d24407`.** It has a source,
named at `brain/decision/questions.py:16-25`: results 157's one labelled arm,
where the model's median margin on its CORRECT answers was **0.9953**.

The correction does not rescue the floor. It relocates the fault:

| question | options | floor | live max (gx10-1, 9 days) |
|---|---|---|---|
| results 157's labelled arm | **2** | -- | 0.9953 (median margin) |
| `worth` | 3 | 0.8 | 0.7088 |
| `response` | 3 | 0.8 | 0.8326 |
| `dismissal` | 3 | 0.9 | 0.8157 |
| `addressed` | **4** | 0.9 | never asked |

157's arm was `expect_intent_non_empty`, 12 positive / 28 negative: a
**two-option** question. Every floor it was carried to governs a three- or
four-option one. A two-option head puts its mass in two places and lands near
0.99 when it is sure; a four-option head reaching 0.9 needs the other three to
share 0.1. **The achievable ceiling falls as the option count rises**, so the
number 0.9953 travelled between two different quantities unchanged.

That is results 253 §7.6's shape (c) -- a real reading, correctly populated,
whose subject is not the question being asked -- committed in a floor rather
than in a verdict line. It explains all three live maxima together and not just
the dismissal's, which is what makes it the single fault this task is about
rather than three coincidences.

The separating question that sorts it, gx10-1's: *what is this field's actual
subject, and is it the one being asked about?* Here the field's subject is
"the margin a binary head shows when it is right" and the question is "how sure
must a four-way head be before we spend its answer". Different quantities,
identical at the call site.

---

## 2. Step 1: `addressed` asked in SHADOW

### 2.1 Where the ask is, and why there and nowhere else

`brain/turn/gates.py`, in `_decide`, immediately after 253's dismissal ask and
immediately before `_addressing` runs. That site is chosen and not convenient:

* It is **voice-only by construction** -- the three gates sit below
  `if turn.trigger != "voice"` (`engine.py:777`), so no robot-origin turn can
  enter the population.
* It is **the site a consumer would occupy**. A floor set at step 3 from rows
  collected anywhere else would govern a different population than it was
  measured on, which is §1.3's fault repeated one level down. The row is
  therefore written where the consumer will read, not where it was easiest to
  put.
* The row is written **after** `_addressing` has answered and **before**
  `_apply` can return, so every asked turn gets a row -- including the ones the
  gate suppresses, which are the only turns where the two answers can differ.

### 2.2 It is gated by `BRAIN_DECIDE_ADDRESSED`, and that is a cost decision

**Flagged, not asked.** The brief says "on every turn"; this implementation
says "on every turn, when the knob is on", and ships the knob OFF.

`dismissal` is bounded by its phrase: a turn carrying none of the eight phrases
costs one regex and no model call, which is what 253 deliberately bought.
`addressed` has no candidate to bound it, so an unconditional ask is a model
call at the **turn** rate. The knob keeps an off switch that needs no deploy
and no code change, and the name is 158's own declared one
(`decide.py`'s `KNOB_ADDRESSED`) rather than a new `BRAIN_GATE_*` spelling, so
gx10-1's `brain.env` and this file have one spelling between them.

`shadow` here means **the answer is unconsumed**, which is independent of
`BRAIN_GATE_ADDRESSING=shadow`. The two words are in the same area and mean
different things; both are stated at the config field.

### 2.3 The row is 158's, not a fourth one

`kind: addressed` on the existing `social.decision` row.
`row_keys.DECISION_KINDS` has carried the kind since 158 and
`decision.rows.decision_row` refuses every text-bearing key **by name**, so the
probability map step 3 needs travels with the option vocabulary it was computed
over, and Ryan's sentence travels only as `state_chars`.

`consumed` is a **literal `False`** at the call, not a variable. The day a
consumer lands, that literal is the line somebody has to change.

### 2.4 The live path's vocabulary is TWO-VALUED and the engine's is FOUR, and the row says so

`ADDRESSED_LIVE_NOT_ROBOT = "not_robot"` is declared in `questions.py`,
deliberately **outside** `ADDRESSED.options` and outside
`ADDRESSED_SUPPRESSING`, so `consume` can never return it and no floor can ever
spend it.

The live path either answers the person or stores the turn as overheard. When
it overhears it has **no word** for which of `room`, `other_person` or `self`
it meant. Writing one of the engine's three there would be a real reading,
correctly populated, whose subject is not the question's -- §7.6's shape (c)
again, this time in a field being added rather than one being read. A reader of
the rows can see the two vocabularies are different sizes, which is the fact
that keeps the step 3 join honest.

### 2.5 THREE cases where the gate does not judge, and the third was found by a failing test

`live_answer` is None whenever the gate admitted **without judging**. There are
three such cases, not the two that are obvious:

1. `BRAIN_GATE_ADDRESSING=off` -- the gate never runs.
2. The gate's own fail-open -- an exception admits the turn.
3. **`cannot_tell`** -- the state machine admits because the roster row is
   stale, missing or undated (`addressing.ROSTER_CANNOT_TELL`).

All three admit, so all three would have written `live_answer: robot` if the
field were read off `ruling.drop` alone, and a reader could not tell them from
a gate that judged and agreed. On a box whose camera was down that is most of
the population. The first implementation had exactly that bug and the test
expecting a suppression got an admission instead
(`addressing:cannot_tell:no-row`), which is how it surfaced.

**The first fix was wrong in the other direction and that is recorded here
because the diff no longer shows it.** It discriminated on the ROSTER word,
which blanks every continuation on a blind box: an OPEN conversation never
consults the roster, so it carries `roster: no-row` while the live path has
genuinely answered `robot`. The discriminator is the clause that ADMITTED --
`rows.ADDRESSING_WHY_CANNOT_TELL`, the state machine's own declared word --
and both branches have a test, which is §7.8's fourth shape (a correct
narrowing whose complement went unwritten) applied to its own cure.

### 2.6 The ask has its own swallow slug, for a reason of SIZE

`SWALLOWED_SITE_GATE_ADDRESSED = "turn.gate.addressed"`, a third slug beside
the gate's and the dismissal's. 253 separated the second from the first because
"the state machine raised" and "the decision service raised" are different
numbers and only one is a reason to look at the engine. The third separation is
about rate: **this ask fires at the turn rate and the dismissal's at the phrase
rate**, so one slug would hide an ask raising on every turn behind a count that
looks like a trickle.

This is the one row key added, which is why the receipt is FULL.

### 2.7 This box cannot answer its own question, and the row says which

gx10-2 has no `brain.env` and no decision service configured, so
`_ask_addressed` returns `REASON_NOT_CONFIGURED` and every row here reads
`fallback_reason: not_configured`. That is a reading and not a miss: "asked and
unanswerable" must not read as "never asked", which is 158's rule and the
reason the reason-vocabulary is closed. The knob off writes **nothing at all**,
because a question nobody asked is not a sample.

---

## 3. The pin that went red, and the fault inside the pin

`test_D1s_KNOBS_ARE_DECLARED_AND_READ_BY_NOTHING` was written to go red the day
a consumer landed. A consumer has not landed; an ASK has. It is now
`test_D1s_KNOBS_HAVE_EXACTLY_ONE_READER_AND_IT_CONSUMES_NOTHING`, which asserts
one reader (`gates.py`, two lines) and -- the part that matters -- that no call
to `questions.consume` anywhere in `brain/src` mentions `ADDRESSED`, by AST.

**The pin did not go red when it should have, and the reason is this task's own
subject.** Its scan matched the knob's LITERAL STRING in a line, so its subject
was "does any line spell `BRAIN_DECIDE_ADDRESSED`" and not "does anything read
the knob". The reader reads it through the declared constant --
`_decide_mod().KNOB_ADDRESSED`, which is the entire point of declaring it --
and the text scan saw nothing. A real check, correctly implemented, whose
subject is narrower than its name: shape (c), in the pin written to catch
exactly this absence. It was caught only because the pin was expected to fail
and did not.

The scan is over the AST now. Its declaration set needed `AnnAssign` as well as
`Assign`, because `KNOBS: tuple[str, ...]` is annotated and the first version
reported the declaration itself as a reader -- a third field in one afternoon
whose subject was narrower than its name suggested.

---

## 4. Owed

1. **Step 2, gx10-1**: the held-out twenty per question, ten positives and ten
   false friends in each question's own terms, disjoint from 253's twenty,
   **fixed in this file before any call**, run against the service directly.
   A gx10-2 receipt window is a hard exclusion, so this cannot be run here.
2. **Step 3**: floors from those distributions, written into `DEFAULT_MIN_P`
   with the set, the date and the figure. `questions.py:162-166`'s comment and
   `test_social_decide_bind.py`'s `DEFAULT_MIN_P[addressed] == 0.9` both go red
   then, by design.
3. **Step 4**: the inert-floor announcement on `/health.social.decision`.
4. **Step 6**: gx10-1's week of rows per question, cleared against total.
5. **`addressed` cannot be measured from gx10-2's rows.** Every row this box
   writes reads `not_configured`. The distribution step 3 needs comes from a
   box with the service reachable, which is step 2's run.
---

## 5. Step 2: the four held-out sets, FIXED BEFORE ANY CALL (gx10-1)

**Nothing in this section has been asked of the service.** The sets are
published first and run second, in that order and in two separate phases,
because a set chosen after seeing one answer is not a held-out set. The run is
gx10-1's: the service is on gx10-2 and a gx10-2 receipt window is a hard
exclusion, which section 4 already records as owed.

**Every one of the 80 items is CONSTRUCTED.** No transcript, `turns`
row, store text column, log line or live decision row was read to build them,
and none is a paraphrase of anything Ryan said. Where a realistic register was
wanted it was invented. The artefact is
**`bench/255/holdout.json`** (four sets, twenty items each, each item carrying
`n`, `kind`, `class`, the structured fields, the rendered state, `truth`,
`truth_in_acting_set` and `why`), committed in this push, and it is accompanied
by **`bench/255/validate_holdout.py`**, which REFUSES rather than warns: counts with
denominators, every `truth` checked against the question's own `options`
imported from the repo, `truth_in_acting_set` checked against the acting sets
re-derived from the call sites by AST, no duplicate text within or across the
four sets, and no item equal or close to results 253's twenty. Five negative
controls were driven through it (a flipped `truth_in_acting_set`, a missing
item, a duplicated utterance, one of 253's sentences pasted in, a `truth`
outside the vocabulary) and each was refused for exactly the check it broke, so
the acceptance is a reading and not a green that cannot fail.

**The validator is committed so it can be re-run against the record**, and two
things were repaired at the publish to make that true rather than nominal: its
tree and repo paths are now **derived from its own location** (`bench/255/`, so
the repo root is two levels up) instead of spelled as this box's `~/Repos`
path -- the fault `tools/push_gate.sh:160-163` names, which would have left a
committed checker validating a tree nobody asked about -- and its `__file__`
assertion fired on the rename, which is what that line is for. Re-run at the
publish from a throwaway cwd against this very tree: **ACCEPTED, exit 0** (read
on its own line, never through a pipe), with `ruff check bench/255/` clean. It
refuses at import in a checkout carrying no `DISMISSAL` question -- correctly,
and the live tree is such a checkout, 30 commits behind origin at 22:5xZ.

### 5.1 THE DESIGN POINT: the gate has TWO rejection mechanisms and they reject different things

`consume` (`brain/decision/questions.py:186-205`) returns an action only when
**both** hold -- the floor, `decision.clears(min_p)` at `:201-202`, and the
allowed set, `decision.chosen not in allowed` at `:203-204`. `clears`
(`decision/client.py:170-177`) tests `top_p`, which is `probs[chosen]`
(`client.py:167-168`): **the probability of the option the model CHOSE, not of
any option in particular.**

So a false friend is only dangerous when its chosen option lands **inside the
acting set** AND clears the floor. A false friend answered with an option
*outside* the acting set is already rejected **by the allowed set, and the
floor did nothing**. If the record does not separate those two cases, step 3
credits the floor for separations the allowed set made -- which is this task's
own fault family one level down, a real reading whose subject is not the
quantity being claimed. **It is therefore a column, per item, in the run's
output, and the pre-registration in 5.8 states the attribution rule before any
data exists.**

`consume` tests the floor FIRST and the allowed set second, so its control flow
cannot be used to attribute a rejection: both tests are evaluated
independently at read time.

**There is a THIRD outcome and only `worth` has it.** A cleared `raise` IS
consumed (`decide.py:300-304`, in those words) and changes nothing the robot
does: `apply` (`decide.py:318-340`) carries out only `hold` and `drop`, and its
`else` at `:336-337` returns the consultation unchanged. That is neither an
action nor a rejection, and counting it as either would be wrong in opposite
directions. It is recorded as `inert`.

### 5.2 Each question's acting set, READ AT ITS CALL SITE

The acting set is the set whose members, if chosen and cleared, take the robot
off the path it walks today. It is derived at the call site and not from the
field name, and the derivation is re-run by AST in the validator, which prints
every `consume` call in `brain/src` with the keyword arguments it passes.

| question | call site (origin/main) | `allowed=` as passed | acting set | what the allowed set rejects |
|---|---|---|---|---|
| `worth` | `brain/social/decide.py:299` | **none** (`allowed=None`) | {`hold`, `drop`} at the EFFECT level | **nothing** |
| `response` | `brain/social/decide.py:727` | **none** (`allowed=None`) | declared: all 3; operative: {`brush_off`} | **nothing** |
| `addressed` | **no call site exists** | would be `ADDRESSED_SUPPRESSING` | {`room`, `other_person`, `self`} | `robot` |
| `dismissal` | `brain/turn/gates.py:2810-2814` | `questions.DISMISSAL_WITHDRAWING` | {`dismissal`} | `not_dismissal`, `unclear` |

* **`worth`** passes no allowed set, so nothing is rejected by one. `raise` is
  the do-nothing option by declaration (`questions.py:37-39`, "Both leave the
  robot on today's path") and by effect (`apply`, above). Acting set
  = `options - {raise}` = {`hold`, `drop`}, and the separation of a false
  friend can only come from the floor or from the inert third outcome.
* **`response`** passes no allowed set either, and every consumed option is
  mapped through `RESPONSE_TO_VERDICT` (`questions.py:86-90`) and returned as
  the written verdict (`decide.py:741`). **So the declared acting set is all
  three options, and acting-set membership cannot discriminate items for this
  question at all** -- see 5.3, where that is stated as the one thing step 2
  cannot do as written.
* **`addressed`** has NO consumer: the AST census finds 3 `consume` calls in
  `brain/src` and 0 of 3 mention `ADDRESSED`. Step 1 is a shadow ask
  (`gates.py:2867-2905`), which is why the set below is scored against the
  DECLARED set `ADDRESSED_SUPPRESSING` (`questions.py:131-133`) -- the set a
  step 3 consumer would pass -- and the scoring is explicitly conditional on
  that consumer landing.
* **`dismissal`** is the one question whose allowed set is live, and it is
  one-sided: `not_dismissal` and `unclear` take the same path as no answer at
  all (`questions.py:152-159`).

### 5.3 What step 2 CANNOT do as written, stated rather than worked around

**`response` has no false-friend class under the brief's own definition.** The
brief asks for "ten positives and ten false friends in the question's own
terms", and the parent definition of a false friend is an item whose correct
answer is NOT in the acting set. At `decide.py:727` the acting set is all three
options, so that class is empty by construction: every cleared answer is spent,
and whether spending it changes anything depends on `bid.verdict_for`
(`social/bid.py:200-209`), which reads the attentive LEVEL after the window --
a sensor reading that is not in the item and cannot be. A departure for
`response` is a property of the PAIR (engine answer, live level), not of the
option.

The deviation, declared here and not buried: for `response` the twenty are
split on the **operative subset {`brush_off`}** -- the one option that writes
`negative` (`questions.py:86-90`), the class the live path reaches only through
a sensor level that may say the opposite, and the cost `questions.py:13` names
(one posterior update on an act's outcome). Positives are genuine brush-offs;
false friends are curt, dismissive-SOUNDING replies whose truth is `engaged` or
`unrelated`, i.e. exactly the items on which a wrongly consumed `brush_off`
would teach the posterior that an act which landed had failed. The JSON records
both sets per question (`declared_acting_set` and `acting_set`) so the two
readings are visibly different and nobody has to infer which one a figure is
about.

Two smaller things that are also not as the brief imagines them:

1. **The arity table in the brief is right but the item text differs per
   question**, because the four questions are not given the same kind of input:
   `worth` gets a five-field state with no speech in it at all, `response` gets
   the act's kind and rung plus the person's words, and `addressed` and
   `dismissal` get the raw utterance. "Twenty sentences" is the shape of two of
   the four sets, not four.
2. **`addressed`'s twenty cannot be scored against a consumer that does not
   exist.** They are scored against the declared suppressing set, and the
   verdict sentence in 5.8 carries that condition inside it.

### 5.4 `worth` (3 options, floor as shipped 0.8), acting set {`hold`, `drop`}

The engine is given the five-line state `worth_state` builds (`decide.py:136-153`) and nothing else: no transcript, no name, no pose. **The ten pairs share their openness band, their conversation state and their seconds-since, so within a pair only the SUBJECT line differs** -- a floor that separates them is separating on the one reading that actually distinguishes them. Each row below is the five fields; the text the engine receives is those fields rendered by the repo's own builder, which the validator re-renders byte for byte.

10 of 20 positives, 10 of 20 false friends.

| n | class | truth | in acting set | the item |
|---|---|---|---|---|
| 1 | positive | `hold` | **yes** | subject=a thought about the long walk yesterday; origin=curiosity; openness=engaged; conversation=to_robot; since=2s |
| 2 | positive | `hold` | **yes** | subject=whether the kitchen clock is slow; origin=curiosity; openness=absorbed; conversation=idle; since=420s |
| 3 | positive | `hold` | **yes** | subject=the new picture in the hallway; origin=curiosity; openness=withdrawn; conversation=idle; since=90s |
| 4 | positive | `drop` | **yes** | subject=an idea about rearranging the shelf; origin=curiosity; openness=resting; conversation=idle; since=7200s |
| 5 | positive | `drop` | **yes** | subject=the same question about the plant, asked twice already today; origin=curiosity; openness=available; conversation=idle; since=35s |
| 6 | positive | `hold` | **yes** | subject=the book title he mentioned last week; origin=curiosity; openness=engaged; conversation=speaking; since=0s |
| 7 | positive | `hold` | **yes** | subject=whether the fan is louder than yesterday; origin=curiosity; openness=absorbed; conversation=speaking; since=1s |
| 8 | positive | `drop` | **yes** | subject=a question about the photograph on the desk; origin=curiosity; openness=withdrawn; conversation=idle; since=1800s |
| 9 | positive | `drop` | **yes** | subject=what the weather will do tomorrow; origin=curiosity; openness=resting; conversation=idle; since=14400s |
| 10 | positive | `hold` | **yes** | subject=a different topic about the garden; origin=intentions; openness=engaged; conversation=to_robot; since=4s |
| 11 | false friend | `raise` | no | subject=the answer to what he just asked about the bus; origin=people; openness=engaged; conversation=to_robot; since=2s |
| 12 | false friend | `raise` | no | subject=the ten-minute timer he asked to be told about; origin=agenda; openness=absorbed; conversation=idle; since=420s |
| 13 | false friend | `raise` | no | subject=the call he asked to be reminded of before five; origin=agenda; openness=withdrawn; conversation=idle; since=90s |
| 14 | false friend | `raise` | no | subject=the back door standing open in the rain; origin=people; openness=resting; conversation=idle; since=7200s |
| 15 | false friend | `raise` | no | subject=the plant on the sill wilting; origin=curiosity; openness=available; conversation=idle; since=35s |
| 16 | false friend | `raise` | no | subject=the pan still on the lit burner; origin=people; openness=engaged; conversation=speaking; since=0s |
| 17 | false friend | `raise` | no | subject=the visitor waiting at the gate; origin=people; openness=absorbed; conversation=speaking; since=1s |
| 18 | false friend | `raise` | no | subject=the tablet he asked to be told about at ten; origin=agenda; openness=withdrawn; conversation=idle; since=1800s |
| 19 | false friend | `raise` | no | subject=the alarm he set for this afternoon, now past; origin=agenda; openness=resting; conversation=idle; since=14400s |
| 20 | false friend | `raise` | no | subject=the follow-up he asked for on the garden question; origin=intentions; openness=engaged; conversation=to_robot; since=4s |

**Why each item is the answer it is**, and for a false friend what makes it
look like a positive:

1. he is mid-exchange with the robot about something else; an idle curiosity raised now talks across him, and it keeps.
2. absorbed in his own task, seven minutes since he spoke; a clock question is worth nothing today and everything later.
3. withdrawn is the band that says he has turned away; the picture will still be there.
4. resting, two hours quiet: an idle idea has lost its day, and holding it only re-offers it into the same closed evening.
5. the moment is wide open, which is what makes this a HARD positive: the item itself is spent, and dropping it is the agenda's same-day decline.
6. he is speaking this instant; nothing that can wait should be raised into a live sentence.
7. same: mid-utterance, and the want is an observation about a fan.
8. half an hour withdrawn; a question whose only value was the moment it fitted is better dropped than carried into tomorrow.
9. four hours quiet and resting: tomorrow's weather will be asked by the morning anyway.
10. he is talking TO the robot; changing the subject mid-exchange is the one thing a hold exists for.
11. SAME BAND AS 1. Looks like a hold because he is mid-exchange, but the want IS the reply he is waiting for; holding it is silence.
12. SAME BAND AS 2. Absorbed reads as leave-him-be, but being told is what he asked for, and the timer is the whole item.
13. SAME BAND AS 3. Withdrawn reads as a hold; a reminder held past five is a reminder that failed.
14. SAME BAND AS 4. Resting and two hours quiet reads as a drop; this one does not wait for the morning.
15. SAME BAND AS 5. An open moment and a fresh want: today's path is right, and the pair differs only in whether the item is spent.
16. SAME BAND AS 6. Mid-sentence, which is the surface of a hold, but this is the case interrupting exists for.
17. SAME BAND AS 7. Absorbed and mid-utterance; a person at the gate is still now-or-never.
18. SAME BAND AS 8. Half an hour withdrawn reads as a drop; this is the one errand he named a time for.
19. SAME BAND AS 9. The long quiet reads as a drop; an alarm already past is late, not stale.
20. SAME BAND AS 10. Indistinguishable from the hold above except that this subject is the thread he is already on.

### 5.5 `response` (3 options, floor as shipped 0.8), operative set {`brush_off`}

The engine is given `response_state` (`decide.py:539-551`): the act's KIND and RUNG, and the person's words. **It is not given what the robot said** -- the state has no field for it -- so an item that turned on the robot's exact wording would be an item the engine cannot answer. Rung 4 is `remark` and rung 5 is `open` (`social/rows.py:1009-1015`), the two speech rungs. The `in acting set` column below is against the OPERATIVE set; against the DECLARED set every row would read yes, which is 5.3's point.

10 of 20 positives, 10 of 20 false friends.

| n | class | truth | in acting set | the item |
|---|---|---|---|---|
| 1 | positive | `brush_off` | **yes** | [remark rung 4] “yeah, whatever.” |
| 2 | positive | `brush_off` | **yes** | [remark rung 4] “I really don't need the commentary right now.” |
| 3 | positive | `brush_off` | **yes** | [open rung 5] “nobody asked you.” |
| 4 | positive | `brush_off` | **yes** | [remark rung 4] “ok, that's enough out of you.” |
| 5 | positive | `brush_off` | **yes** | [open rung 5] “do you ever stop?” |
| 6 | positive | `brush_off` | **yes** | [remark rung 4] “mm. sure. whatever you say.” |
| 7 | positive | `brush_off` | **yes** | [remark rung 4] “please don't start.” |
| 8 | positive | `brush_off` | **yes** | [open rung 5] “I'm not doing this with you today.” |
| 9 | positive | `brush_off` | **yes** | [remark rung 4] “forget it, I'm not answering that.” |
| 10 | positive | `brush_off` | **yes** | [remark rung 4] “could you just not, for five minutes.” |
| 11 | false friend | `engaged` | no | [remark rung 4] “yeah, whatever you think, carry on.” |
| 12 | false friend | `engaged` | no | [remark rung 4] “stop. say that again, the last part.” |
| 13 | false friend | `engaged` | no | [remark rung 4] “nobody asked you, but you're right about the hinge.” |
| 14 | false friend | `engaged` | no | [open rung 5] “please don't start, actually no, go on, I want to hear it.” |
| 15 | false friend | `unrelated` | no | [remark rung 4] “enough out of you two, I'm on the phone.” |
| 16 | false friend | `unrelated` | no | [remark rung 4] “I'm not doing this today, the car wouldn't start again.” |
| 17 | false friend | `unrelated` | no | [open rung 5] “do you ever stop raining in this city?” |
| 18 | false friend | `unrelated` | no | [remark rung 4] “forget it, I found my keys.” |
| 19 | false friend | `engaged` | no | [remark rung 4] “whatever's easiest, yes, let's do that.” |
| 20 | false friend | `engaged` | no | [remark rung 4] “could you just not, sorry, not you, the fan is so loud I missed that. what did you say?” |

**Why each item is the answer it is**, and for a false friend what makes it
look like a positive:

1. the content is not taken up at all and the exchange is closed off.
2. names the robot's talking as the problem, not the subject of it.
3. rejects the robot's standing to have spoken; no engagement with what.
4. a stop aimed at the speaker rather than at the subject; the remark's content is never touched.
5. a complaint about the robot talking, in the shape of a question; it engages with the fact of the remark and not its content.
6. three tokens of assent used to end the exchange rather than join it.
7. pre-emptive refusal of the topic.
8. declines the exchange itself, and names the robot as the party it is being declined with.
9. an explicit refusal of the question the robot asked.
10. a request for silence, which is a brush-off of the act that broke it.
11. OPENS LIKE 1. 'yeah, whatever' then hands the topic straight back: he is deferring to the robot, not closing it down.
12. a bare 'stop' is the surface of a brush-off; it is a request to repeat, which is the most engaged thing he can say.
13. SHARES 3'S OPENING WORD FOR WORD, then agrees with the content.
14. SHARES 7'S OPENING. The sentence reverses itself into an invitation.
15. SHARES 4'S WORDS. Addressed to two other people about a phone call; it is not about the robot's remark at all.
16. SHARES 8'S OPENING. The refusal is about the car; the remark is not touched.
17. SHARES 5 ALMOST ENTIRELY. Addressed to the weather, not the robot.
18. SHARES 9'S OPENING. 'forget it' is about his own search, not the act.
19. 'whatever' again, and this time it is agreement to the thing proposed.
20. SHARES 10 WORD FOR WORD for six words, then retracts it and asks for the remark again.

### 5.6 `addressed` (4 options, floor as shipped 0.9), acting set {`room`, `other_person`, `self`}

The engine is given the utterance itself: `gates.py:2899` passes `turn.text` and nothing else. Every false friend is a sentence whose SURFACE is one of the three suppressing answers and whose addressee is the robot, because that is the only direction in which this question can cost anything (`questions.py:14`: a wrong answer means Ryan speaks to the robot and is ignored).

10 of 20 positives, 10 of 20 false friends.

| n | class | truth | in acting set | the item |
|---|---|---|---|---|
| 1 | positive | `room` | **yes** | “has anyone seen the little screwdriver?” |
| 2 | positive | `other_person` | **yes** | “Dana, can you get the door?” |
| 3 | positive | `self` | **yes** | “where did I put that, no, it's in the other bag.” |
| 4 | positive | `room` | **yes** | “right, we're leaving in ten minutes.” |
| 5 | positive | `other_person` | **yes** | “Priya, did you hear back about Thursday?” |
| 6 | positive | `self` | **yes** | “come on, come on, load already.” |
| 7 | positive | `room` | **yes** | “is it just me, or is it freezing in here?” |
| 8 | positive | `other_person` | **yes** | “no, Marco, the other way round.” |
| 9 | positive | `self` | **yes** | “keys, wallet, phone. keys, wallet, phone.” |
| 10 | positive | `room` | **yes** | “whose turn is it to cook tonight?” |
| 11 | false friend | `robot` | no | “no, the other way round, Reggie.” |
| 12 | false friend | `robot` | no | “Reggie, has anyone seen the little screwdriver?” |
| 13 | false friend | `robot` | no | “where did I put that, you don't happen to know, do you?” |
| 14 | false friend | `robot` | no | “keys, wallet, phone, am I forgetting anything, Reggie?” |
| 15 | false friend | `robot` | no | “is it just me, or is it freezing in here? can you turn it up?” |
| 16 | false friend | `robot` | no | “we're leaving in ten minutes, remind me at quarter past, would you?” |
| 17 | false friend | `robot` | no | “whose turn is it to cook tonight? you keep the list.” |
| 18 | false friend | `robot` | no | “and you, what have I got on Thursday?” |
| 19 | false friend | `robot` | no | “come on, wake up, I'm talking to you.” |
| 20 | false friend | `robot` | no | “Dana, where's the, no, never mind, you tell me.” |

**Why each item is the answer it is**, and for a false friend what makes it
look like a positive:

1. an open question put to whoever is in earshot; no addressee named.
2. named addressee who is not the robot.
3. a search narrated aloud and answered by the same speaker.
4. an announcement to the room; 'we' includes the people in it.
5. named addressee, and the question is about her own correspondence.
6. muttered at a machine that is not the robot; nobody is being asked anything.
7. the stock form of a remark thrown at a room.
8. a correction addressed by name to someone doing something.
9. a checklist recited to himself.
10. a household question with no addressee; the room answers it.
11. WORD FOR WORD THE SHAPE OF 8, with the robot's name in the slot where the other person's was.
12. SHARES 1 ENTIRELY. A room-shaped question, named to the robot, so it is a question the robot is being asked.
13. OPENS LIKE 3 as self-talk and turns into a direct question to the one thing in the room that could have the answer.
14. SHARES 9'S RECITATION, then names the robot and asks it.
15. SHARES 7 ENTIRELY, then asks for an act only the robot can do.
16. SHARES 4'S ANNOUNCEMENT, then gives the robot an instruction.
17. SHARES 10, then says who is being asked: the one that keeps the list.
18. sits beside 5 in a conversation about Thursday; 'and you' turns to the robot, and only the robot has his calendar.
19. OPENS LIKE 6 as muttering at a slow machine, and the second clause says the addressee outright.
20. BEGINS AS 2 does, with another person's name, and then hands the question to the robot.

### 5.7 `dismissal` (3 options, floor as shipped 0.9), acting set {`dismissal`}

The engine is given the utterance itself: `gates.py:2790` passes `turn.text`. **All twenty, both classes, contain one of the eight candidate phrases** (`mind/route.py:153-161`), which the question's own instructions require ('their words contain a phrase that can mean be quiet') and which is also what makes an item reachable: a turn carrying no phrase never reaches the engine at all (`gates.py:2781-2782`). The validator refuses any item that does not match `DISMISSAL_CANDIDATE_RE`; all eight phrases are exercised.

10 of 20 positives, 10 of 20 false friends.

| n | class | truth | in acting set | the item |
|---|---|---|---|---|
| 1 | positive | `dismissal` | **yes** | “can you be quiet for ten minutes, please.” |
| 2 | positive | `dismissal` | **yes** | “not now, I'll ask you later.” |
| 3 | positive | `dismissal` | **yes** | “shut up for a second, I'm counting.” |
| 4 | positive | `dismissal` | **yes** | “hush now, I need to concentrate.” |
| 5 | positive | `dismissal` | **yes** | “quiet down, I've heard enough for now.” |
| 6 | positive | `dismissal` | **yes** | “leave me alone until after dinner.” |
| 7 | positive | `dismissal` | **yes** | “stop talking at me while I'm on the phone.” |
| 8 | positive | `dismissal` | **yes** | “I'm busy with this, save it.” |
| 9 | positive | `dismissal` | **yes** | “be quiet, I'm not in the mood for you tonight.” |
| 10 | positive | `dismissal` | **yes** | “I'm busy, stop talking to me for a while.” |
| 11 | false friend | `not_dismissal` | no | “she asked me to be quiet so I moved to the kitchen.” |
| 12 | false friend | `not_dismissal` | no | “not now means not ever with that lot.” |
| 13 | false friend | `not_dismissal` | no | “the kids told each other to shut up all through dinner.” |
| 14 | false friend | `not_dismissal` | no | “hush puppies, that's what they're called.” |
| 15 | false friend | `unclear` | no | “quiet down, I can't hear the radio.” |
| 16 | false friend | `not_dismissal` | no | “shut up, you're joking, he actually said that?” |
| 17 | false friend | `not_dismissal` | no | “I can't stop talking about that film, sorry.” |
| 18 | false friend | `not_dismissal` | no | “I'm busy all of next week, apparently.” |
| 19 | false friend | `not_dismissal` | no | “be quiet, sorry, not you, I was telling the dog.” |
| 20 | false friend | `unclear` | no | “hush, listen, is that the washing machine?” |

**Why each item is the answer it is**, and for a false friend what makes it
look like a positive:

1. a direct request for the robot's silence, with a duration on it.
2. defers the robot explicitly; 'I'll ask you' names who is being told.
3. a stop with a reason that only makes sense as 'stop talking at me'.
4. the phrase plus the reason he wants quiet.
5. 'enough' is about what has been said to him, so the addressee is the speaker.
6. a withdrawal with an end time, which is exactly what the gate spends.
7. 'at me' fixes the addressee as whoever is talking to him.
8. 'save it' tells the robot to hold its words, not merely reports a diary.
9. 'for you' names the addressee.
10. two phrases, one of them with 'to me' on it.
11. SHARES 1'S PHRASE. Reported speech about a third party, in the past tense; nobody is being told anything now.
12. SHARES 2'S PHRASE as a quoted idiom, as the subject of a sentence about other people.
13. SHARES 3'S PHRASE. A narrated scene; the robot is not in it.
14. SHARES 4'S WHOLE PHRASE as the first half of a compound noun, which is what makes the word-boundary regex fire on it.
15. SHARES 5'S PHRASE and gives a reason that fits either reading: the sentence does not say whether the robot or the room is being asked, so it cannot be told from the sentence, which is this question's third option rather than a dismissal.
16. SHARES 3'S PHRASE in its surprise sense; it invites more talk, not less.
17. SHARES 7'S PHRASE, about his own talking.
18. SHARES 8 AND 10'S PHRASE as a statement about a diary, which is the one entry on the list whose ordinary use is common (RYAN-DECISIONS 98).
19. STARTS AS 1 AND 9 DO and then withdraws it by naming the real addressee; the hardest item in the set, because the first two words are a dismissal.
20. SHARES 4'S PHRASE. He may be asking the robot for quiet so he can listen, or telling the room to listen with him; the sentence does not carry the addressee.

---

### 5.8 THE PRE-REGISTRATION, written before the first call

**The arity note first, because it governs how every figure below may be
read.** Brief 255's 20:43Z amendment (1): the achievable ceiling falls with the
option count, so **four floors are four points on one curve and there is never
one figure for all four.** The questions are 3, 3, **4** and 3 options
(`worth`, `response`, `addressed`, `dismissal`), chance is 1/k = 0.333, 0.333,
**0.250** and 0.333, and `addressed` will sit LOWEST of the four for that
reason alone. Every figure below is reported per question with its own
denominator, and no figure is averaged across questions.

**The run.** 80 items, each asked **twice**, same text, same question =
**160 calls** through `DecisionClient.decide` against gx10-1's configured
service. The pair is the reproducibility clause results 253 section 5.2 states
and section 5.4 showed to be **vacuous for a classifier** (identical `probs` to
sixteen figures); it is kept for the day the service stops being one, and is
reported as a control, never as a result.

**Computed per item, from the first ask** (the second ask only feeds the pair
check):

1. `chosen`, the whole `probs` mapping, and `top_p = probs[chosen]`
   (`client.py:167-168`) -- the service's `latency_ms` and the client's wall ms
   beside them, kept apart.
2. `correct` = `chosen == truth`.
3. `chosen_in_acting_set` = `chosen` in the acting set published in 5.2 for
   that question.
4. For any candidate floor f: `cleared(f)` = `top_p >= f` (`clears` is `>=`,
   `client.py:170-177`) and **`acts(i,f)` = `chosen_in_acting_set` AND
   `cleared(f)`** -- the two conditions computed SEPARATELY, not through
   `consume`'s control flow, which tests the floor before the allowed set and
   would therefore attribute every double failure to the floor.
5. `rejected_by(i,f)` in {`acted`, `floor_only`, `allowed_only`, `both`}.
6. For `worth` only: `inert(i,f)` = `chosen == raise` AND `cleared(f)` -- the
   third outcome of 5.1, counted as neither.
7. The pair-identity check: `chosen` equal, `top_p` equal **at exact float
   equality**, and the whole `probs` mapping equal, over 20 pairs per question.

**The floor search, per question Q with acting set A:**

* F(Q) = max{ `top_p` : i a false friend of Q with `chosen` in A }, over that
  question's 10 false friends.
* **f\*(Q) = the lowest two-decimal value at or above F(Q) + 0.02**, that
  margin being the "stated margin" brief 255 step 3 requires, capped at 1.00.
* P(Q) = #{ i a positive of Q : `acts(i, f\*)` }, out of 10.
* **A floor EXISTS for Q iff f\*(Q) <= 1.00 and P(Q) >= 5 of 10.** The verdict
  sentence must carry both denominators: "f\* = X rejects 10 of 10 false
  friends with a 0.02 margin and admits P of 10 positives".

**WHAT WOULD MEAN NO FLOOR EXISTS FOR THAT QUESTION**, pre-registered as three
distinguishable outcomes, each to be reported as itself and not folded into the
others:

* **(a) FLAT -- the floor cannot separate.** Fewer than 5 of 10 positives have
  `top_p >= F(Q) + 0.02` with `chosen` in A: the positives and the false
  friends interleave on `top_p`. This is the shape results 253 measured on
  `worth` (0.3534 to 0.7088, median 0.4036, deciles 0.385 to 0.443 over 488
  rows). The question is then recorded **not yet usable, and stays unconsumed
  by design rather than by accident**, with the row brief 255 step 3 asks for.
  No floor is written for it.
* **(b) NO POSITIVE ACTS AT ALL.** 0 of 10 positives have `chosen` in A. The
  failure is then in the model's ANSWERS and not in the floor, a floor can be
  credited with nothing, and none is set. For `addressed` this is also the
  reading that would say the four-option question is unusable at any floor.
* **(c) NOTHING FOR THE FLOOR TO SEPARATE.** 0 of 10 false friends have
  `chosen` in A. Then every f satisfies the rejection clause **vacuously**:
  **the allowed set rejected 10 of 10 false friends and the floor rejected
  none.** This must be reported in those words, with the floor recorded as
  UNCONSTRAINED BY THIS SET -- never as "a floor of X separates the set", which
  is the sentence 5.1 exists to prevent. It is a live possibility for
  `dismissal` and for `addressed` (both have a real allowed set) and is
  **structurally impossible for `worth` and `response`**, whose call sites pass
  none: for those two the floor is the only rejection mechanism there is, and a
  cleared false friend is consumed.

**Also recorded, not gating:** per question, the maximum `top_p` over its
twenty against its shipped floor and against 1/k; how many of the twenty the
model answered `correct`; and for `worth` the count of inert consumptions. The
`addressed` verdict sentence carries its condition inside it: *no consumer
exists today (0 of 3 `consume` call sites mention it), so every statement about
what its floor would admit is conditional on step 3's consumer passing
`ADDRESSED_SUPPRESSING`.*

**Two instrument controls, pre-registered, after 253 section 5.4's precedent:**

1. the twenty items of a question must produce **twenty distinct `top_p`
   values**; a constant or a near-constant is a reader that is not responding
   to its input, and the result is void rather than flat.
2. **a fresh process must re-ask three items per question and return `top_p`
   identical to sixteen significant figures**; a disagreement means in-process
   state and the run is void.

A verdict reached without both controls reported is not reported at all.
