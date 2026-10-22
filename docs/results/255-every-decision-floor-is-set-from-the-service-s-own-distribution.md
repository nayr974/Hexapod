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
