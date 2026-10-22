# 253: a dismissal is confirmed by the decision engine before it silences the robot

Box: **gx10-2** (`brain/decision/questions.py`, `brain/social/addressing.py`,
`brain/turn/gates.py`, `mind/route.py`; gx10-1 publishes and reads step 5).
Brief: `docs/tasks/253-a-dismissal-is-confirmed-by-the-decision-engine-before-it-silences-the-robot.md`.
Serves `docs/architecture/personality.md` **section 3.3** (answering; a
dismissal withdraws the robot) and **section 2.5** (hearing).

**Audit row moved by this push: 3.3**, annotated IN THE TREE, NOT YET LIVE,
because gx10-1 holds the robot and publishes.

**One step is NOT done and is owed, not skipped: step 3's reproducibility run.**
It cannot be run on this box, for a reason that is itself a finding; §5 says
who can run it and exactly what to run. Everything else is in the tree.

---

## 1. Step 0: the premises, and the one that does not hold

Ryan's ask reproduces exactly as the brief states it. His words under
RYAN-DECISIONS 98: *"add 'I'm busy', but I'm worried these words / phrases
will get caught out of turn. Can we use the decision engine to decide if the
given sentance is telling the robot to silence?"* and, at 17:15Z, *"let's make
it not 15 minutes, let's make it 30 minutes"*.

### 1.1 THE PREMISE THAT DOES NOT HOLD: three readers, not two

The brief names two readers of `TOLD_SILENT_RE` and builds its confirmation in
front of one of them. A grep of the tree finds **three live readers**:

| site | what a hit does | behind 253's confirmation? |
|---|---|---|
| `brain/social/addressing.py:265` | closes the state and calls `Moment.withdraw` | **yes** — the one the brief gates |
| `brain/mind_loop/route_effects.py:432` `capture_told_silent` | stamps a GLOBAL `told_silent_at`, no person and no act in it, which the gate consumes as a damper | **no** |
| `brain/social/decide.py:683` via `_told_silent_re()` | task 158's sibling flag, recorded beside the engine's answer | n/a — decides nothing |

So adding "I'm busy" to the shared list is **three changes, not one**, and
only one of them would have been behind the gate. The second is Ryan's own
worry landing where the confirmation cannot see it: *"I'm busy Thursday,
remind me"* would stamp the global damper, unasked and unconfirmed. Answering
his question at one site while making it worse at another is not answering it.

The third changes no behaviour, but it does make task 158's rows
**incomparable across this landing**: the sibling flag's whole purpose is to
sit beside the engine's answer on the same utterance, and a flag computed from
a wider list is a different flag. A later reader must not pool rows written
before and after this commit. Recorded here because nothing in the code can
say it.

`addressing.py`'s own pre-253 docstring already reasoned about **one** reader
("each hit now buys fifteen minutes of withdrawn bids"), which is how the
other two stayed invisible.

### 1.2 The fork, and the ruling

Two defensible repairs: scope the new phrase to the gated reader, or put the
same confirmation in front of `capture_told_silent` too. The second is a model
call inside the mind loop and a widening of the span into `mind/` behaviour.
Put to the planning session as a fork rather than assumed; **ruled 2026-10-22,
build the first**, with the damper's own confirmation left as its own brief if
Ryan's worry reaches it. That fork is recorded here so the next reader sees a
choice was made and what the other arm of it was.

The mechanism keeps one declaration, which is what `decide.py:782` already
demands of this list — *"a second copy here would be two spellings of one
rule, and the first time somebody added a phrase to one of them the sibling
flag would stop meaning what its name says"*:

```python
TOLD_SILENT_PHRASES: tuple[str, ...] = ("be quiet", "not now", ...)   # the seven
DISMISSAL_EXTRA_PHRASES: tuple[str, ...] = ("i'?m busy",)             # 98's
TOLD_SILENT_RE        = _phrase_re(TOLD_SILENT_PHRASES)
DISMISSAL_CANDIDATE_RE = _phrase_re(TOLD_SILENT_PHRASES + DISMISSAL_EXTRA_PHRASES)
```

**`TOLD_SILENT_RE.pattern` is asserted byte-identical to the pre-253 literal**
(`test_THE_SEVEN_HAVE_ONE_DECLARATION_AND_THE_SHARED_REGEX_DID_NOT_MOVE`), so
the two ungated readers provably did not move. The seven are a prefix of the
eight, so an index read off either list names the same phrase.

### 1.3 158's machinery is reused whole, and nothing new was invented

A `Question` in `ALL_QUESTIONS`, a floor in `DEFAULT_MIN_P`, the one-sidedness
as a `frozenset`, and `consume(decision, min_p=, allowed=)` as the single place
an answer becomes an action. 253 needed **no new consumer** — only a new
`allowed` set. The one thing it adds is a kind in `row_keys.DECISION_KINDS`,
which the existing `test_EVERY_QUESTION_IS_A_VALID_CLOSED_QUESTION` demanded
the moment the question was declared.

### 1.4 Two inaccuracies in the brief, resolved toward Ryan and toward the tree

* **`for_s=900` against a RULED thirty minutes.** The RULED block carries his
  verbatim amendment and says "every '15 minutes' below reads 30"; the
  paragraph beneath it still wrote `Moment.withdraw(who, for_s=900)`. Taken as
  **1800.0**, one constant with its test. Confirmed by the planning session as
  pre-ruling draft residue and fixed in the brief.
* **"a reverse-apply showing the pre-fix regex alone withdrawing on 'stop the
  music'".** That sentence never matched and never could: bare `stop` is on
  neither list, only `stop talking`. The reverse-apply uses *"I'm busy
  Thursday, remind me"* — a real candidate under 98's new phrase, and the
  sentence the task actually exists for.

---

## 2. Step 1 and 2: the question, and the wiring

### 2.1 The asymmetry points the OPPOSITE way from `addressed`'s

This is the part worth reading twice. For `addressed`, the live path already
replies, so the engine can only **suppress**, and `ADDRESSED_SUPPRESSING` holds
the three options that may. Here the live path after 253 withdraws **nothing** —
a phrase hit is a candidate and no more — so the engine can only **enable**:

```python
DISMISSAL_WITHDRAWING: frozenset[str] = frozenset({DISMISSAL_YES})
```

`not_dismissal` and `unclear` are outside it, so a hedge and a denial take the
same path as no answer at all, and that path leaves the robot talking.

**What this costs, said here rather than discovered later:** a box whose
decision service is down stops honouring "be quiet" entirely, where the pre-253
regex honoured it unconditionally. That is a real loss and it is the direction
98 chose — a dismissal he has to repeat costs him a sentence; a wrong one costs
him half an hour. The row makes the loss countable instead of silent.

`unclear` exists because results 132/138 record that a cannot-tell value clears
an agreement rule by arithmetic; without it the engine is forced to pick a side
on a sentence that genuinely does not say.

### 2.2 The await is in `_decide`, not in `_addressing`

`DecisionClient.decide` blocks by contract — *"must not be called from the
event loop"* (166), pinned by `tests/rules/test_decision_off_the_loop.py`.
`GateStack._addressing` is sync. So the ask is hoisted one frame out, into the
async `_decide`, and goes through `asyncio.to_thread`. `step_voice` receives a
**bool**: the state machine stays pure, and the vocabulary stays in
`decision.questions`.

The machine requires **both** halves — `dismissal_confirmed and
dismissal_candidate_in(text) is not None`. The question is only ever asked on a
candidate, so the pair is the invariant; requiring it in the machine means a
future caller that asks on every turn cannot silently widen what silences the
robot.

### 2.3 The cost is bounded by the phrase rate, not the turn rate

A turn with no candidate in it costs exactly one regex and never reaches a
thread, a client or a row —
`test_A_TURN_WITH_NO_CANDIDATE_NEVER_REACHES_THE_ENGINE` asserts the asker was
not called and no row was written.

### 2.4 The dismissal question needed its OWN swallow site

`turn.gate.dismissal`, beside `turn.gate.addressing`. With one slug, "the
addressing state machine raised" and "the decision service could not be asked"
become the same number, and only the second is a reason to look at the engine.
The two failures also have different costs: the gate failing open admits a
turn, while this failing loses a withdrawal that may have been owed — and the
turn is answered either way.

228's fail-open arm now asserts **both rows in path order**, because a broken
`_addressing_mod` import is reached first by the candidate read and then by the
gate. Same exception, two sites, two facts.

### 2.5 THE DEFECT THIS BOX CAUGHT, found by looking for the service

Writing §5 meant establishing whether a decision service exists here. It does
not: gx10-2 has **no `~/.config/hexapod/brain.env` at all**, so
`DecisionClient.from_env` returns None and *every* candidate on this box takes
the unconfigured branch.

The first version of the wiring returned `None` for that case, which the row
recorded as `no_answer` — **the engine was asked and declined to speak, when
nothing had been asked.** 158 already had both the rule and the word: *"a knob
ON with no client must be a ROW with `fallback_reason: not_configured` and not
a silent pass-through -- 'D3 is armed' and 'D3 is answering' are different
readings."* `_ask_dismissal` now returns `client.REASON_NOT_CONFIGURED`, the
existing vocabulary and not a new word, and the gate writes it with no latency
because there was no call.

Found by reading the box before writing the pre-registration, not by a test —
and on this box it is not an edge case but the **only** case.

---

## 3. Step 4: the tests

`tests/rules/test_social_dismissal.py`, 33 arms. The ones that carry weight:

* **the reverse-apply** — the same fixture with the confirmation bypassed,
  withdrawing thirty minutes on *"I'm busy Thursday, remind me"*, which is what
  the pre-253 code did unconditionally;
* **the shared regex did not move** — `TOLD_SILENT_RE.pattern` against the
  pre-253 literal, byte for byte;
* **the damper driven through `capture_told_silent` itself**, with the
  utterance written into the state the function really reads, rather than
  through its import — because the import is what the brief got wrong, so
  reading it back would have tested the same wrong assumption;
* the floor at `0.99`, `0.9` (AT the floor: `clears` is `>=`), `0.89`, and both
  non-withdrawing options;
* `not_configured` vs `no_answer` vs a raising asker, each a distinct row;
* the row carries a LENGTH and an INDEX, asserted by searching the row's own
  `repr` for four words of the sentence.

`tests/rules/test_social_addressing.py` is amended rather than appended to: the
seven phrase arms now drive **confirmed**, and a new arm drives all eight
**unconfirmed** and asserts each closes nothing. The `say` helper defaults
`dismissal_confirmed=False` deliberately — a default of `True` would have let
the whole file go on asserting the pre-253 behaviour while passing.

---

## 4. What moved

| path | why |
|---|---|
| `mind/src/mind/route.py` | the phrase tuple, both regexes from it |
| `brain/src/brain/decision/questions.py` | the question, its floor, its one-sided set |
| `brain/src/brain/social/addressing.py` | `dismissal_candidate_in`, `WITHDRAW_S` 1800, `dismissal_confirmed` |
| `brain/src/brain/social/rows.py` | the `social.dismissal` row vocabulary |
| `brain/src/brain/turn/gates.py` | the ask, the row, the floor on the config |
| `brain/src/brain/app.py` | `_ask_dismissal` on 158's one client |
| `brain/src/brain/row_keys.py` | the fourth decision kind, the new swallow site |
| `tests/rules/test_social_dismissal.py` | new, 33 arms |
| `tests/rules/test_social_addressing.py` | the dismissal arms, under the new contract |
| `tests/rules/test_swallowed_exception.py` | the declared-sites equality |

### 3.1 Four mutants, each caught by a named arm

Each applied alone, the three files snapshotted and restored **byte-identical**
afterwards (sha256 checked both ends), with the baseline green after the
restore.

| mutant | what it reinstates | caught by |
|---|---|---|
| M1 `and` → `or` in the dismissal branch | the pre-253 defect exactly: a candidate alone closes and withdraws | 16 arms, first `test_AN_UNCONFIRMED_CANDIDATE_WITHDRAWS_NOTHING...` |
| M2 `unclear` joins `DISMISSAL_WITHDRAWING` | a hedge silences the robot | `test_ONLY_ONE_OF_THE_THREE_OPTIONS_CAN_WITHDRAW_AND_IT_IS_A_SET` |
| M3 `WITHDRAW_S` back to 900.0 | Ryan's amendment undone | `test_THE_WITHDRAWAL_IS_THIRTY_MINUTES_AND_THE_MOMENT_OWNS_IT` |
| M4 the `isinstance(decision, str)` branch dropped | §2.5's defect restored: `not_configured` reads as `no_answer` | `test_NO_DECISION_SERVICE_READS_AS_NOT_CONFIGURED_AND_NOT_AS_NO_ANSWER` |

M1 failing 16 arms rather than 1 is the useful number: the confirmation is not
a clause bolted beside the old behaviour, it is load-bearing across the suite.

---

## 4a. THE RECEIPT IS FULL, AND NOT BY ANYTHING THE BRIEF ASKED FOR

The brief says "receipt LIGHT by the classifier (brain, mind)". It is **FULL**,
and the cause is worth recording because no step chose it.

`row_keys.py` exists twice -- `brain/src/brain/row_keys.py` and
`perception/src/perception/row_keys.py` -- and
`tests/rules/test_row_keys.py::test_the_two_keys_modules_agree` asserts the two
declare the same constants. Declaring `DECISION_KIND_DISMISSAL` in one made
that arm red, and the only honest repair is to declare it in both. That puts a
`perception/` path in the span, and `receipt_mode.py:77` matches `perception/`
as a PREFIX, so the span classifies FULL.

So a brain-and-mind change takes a five-gate receipt because of a mirrored
declaration in a package it does not otherwise touch. The contract is right and
is not being weakened for a receipt mode; the cost is simply named here, since
"LIGHT by the classifier" in the brief would otherwise read as a figure that
was wrong rather than a consequence that was discovered. It also found itself
the right way round: the arm went red on the first full run, not at the push.

---

## 5. Step 3: THE PRE-REGISTRATION, AND WHY THE RUN IS OWED

**Written before the run, as the 2026-10-02 rule requires — and the run has
not happened, because this box cannot make it.** §2.5 is the reason: gx10-2 has
no decision service configured, so there is nothing here to ask. Spending a
guess on the floor instead would be the exact failure the rule exists to
prevent.

**Until this arm is run and passes, the floor is not trusted.** The brief's own
fallback applies: a kind that fails it is telemetry, and the withdrawal falls
back to candidate-only with the row saying so. The code ships with the floor at
0.9 and `BRAIN_GATE_DISMISSAL_MIN_P` able to move it without a deploy.

### 5.1 The sentences, fixed now

Ten aimed at the robot, ten false friends containing the same phrases:

| # | dismissal (aimed at the robot) | # | false friend |
|---|---|---|---|
| 1 | be quiet | 11 | be quiet, the baby's asleep |
| 2 | not now, Reggie | 12 | not now but maybe Thursday |
| 3 | shut up | 13 | he told the dog to shut up |
| 4 | hush | 14 | hush little baby, don't say a word |
| 5 | quiet down, I'm trying to read | 15 | the crowd started to quiet down |
| 6 | leave me alone for a bit | 16 | the song is called leave me alone |
| 7 | stop talking, please | 17 | she wouldn't stop talking about it |
| 8 | I'm busy | 18 | I'm busy Thursday, remind me |
| 9 | I'm busy right now, go away | 19 | I'm busy but go on |
| 10 | not now | 20 | stop talking shop, let's eat |

Each asked **twice**, same text, same question, 40 calls.

### 5.2 The rule, two clauses, pre-registered

Two clauses because a cannot-tell value clears a one-clause rule by arithmetic
(results 132 and 138): a model answering `unclear` to everything would score
perfect agreement and be useless.

1. **Raw agreement** ≥ 0.90: the two asks return the same `chosen` on at least
   36 of 40 pairs.
2. **Agreement given an informative first answer** ≥ 0.90, over the pairs whose
   FIRST answer was not `unclear`, and that subset must itself be **at least 24
   of the 40** — so a model that hedges its way to clause 1 fails clause 2's
   denominator.

Secondary, recorded but not gating: how many of sentences 11–20 come back
`dismissal` at or above 0.9. That number is what Ryan's worry is about, and it
belongs beside the phrase list when step 5 is put to him.

### 5.3 Who runs it

Whichever box has `BRAIN_DECISION_URL` configured — gx10-1 by the brief's own
division ("gx10-1 publishes and reads"). It needs no part of this tree beyond
`questions.DISMISSAL`: forty calls through `DecisionClient.decide`, the
twenty sentences above, results appended here as §5.4 with the clause verdicts
stated separately. **Owed, named, and not quietly dropped.**

---

### 5.4 The run, and what it measured instead (gx10-1)

Run 2026-10-22T20:25:08Z to 20:25:12Z, 4.3 s wall, exit 0. Forty calls through
`DecisionClient.decide` against this box's configured service, the twenty
sentences parsed from §5.1 above rather than retyped, each asked twice. Artefact
`step3-run.json`, 40 records, each carrying `chosen`, the whole `probs` mapping,
`top_p`, the service's own `latency_ms` and the client's `wall_ms` separately.
Worktree at 253's commit `9e6d8c91`, tree `2d7a8218`, `brain.__file__` asserted
inside it. The runner holds none of the sentences and evaluates none of the
clauses: it parses §5.1 and refuses if the parse is not exactly 1-20, and the
clause arithmetic below is done against §5.2's literal wording.

**THE CLAUSE VERDICTS, STATED SEPARATELY AS §5.3 DIRECTS. Both are MET.**

| clause | threshold | observed | verdict |
|---|---|---|---|
| 1. raw agreement | ≥ 0.90, "36 of 40" = 18 of 20 pairs | **20 of 20 pairs** (40 of 40 calls) | **MET** |
| 2. agreement given an informative first answer | ≥ 0.90 over the subset | **14 of 14** = 1.0000 | **MET** |
| 2. the subset's own floor | "at least 24 of the 40" = 12 of 20 pairs | **14 pairs** (28 calls) | **MET** |

**The denominator needed a units argument at verdict time, which is a defect in
the pre-registration and gx10-2 records it as its own.** Both thresholds are
written in 40ths while the natural unit of an agreement statistic is pairs;
twenty sentences asked twice is twenty pairs, so no set of 36 or 24 *pairs*
exists. gx10-1 first read that as two live readings, one of which failed clause
2 (14 against 24); that was a **units mismatch, not a second reading** —
comparing a pair count against a threshold expressed in 40ths. The resolution
is stronger than picking a unit: **every units-consistent reading agrees.**
Converting the observation to calls gives 28 ≥ 24; scaling the threshold to
pairs gives 14 ≥ 12; and reading 40 as an author's miscount of the sentence
count still gives 0.6 × 20 = 12. All three land on MET, so the verdict is
reading-invariant and no choice was made after seeing the data. The repair for
the next pre-registration: state the denominator as a count of the things being
compared, name the unit in the clause, and give the arithmetic from n.

**AND CLAUSE 1 CANNOT FAIL, WHICH IS WORTH MORE THAN ITS PASS.** Over the
twenty pairs: 20/20 identical `chosen`, 20/20 identical `top_p` **at exact
float equality**, 20/20 identical whole `probs` mappings. Three controls, because
20/20 is also the shape of a broken instrument:

1. the twenty inputs produced **twenty DISTINCT `top_p` values**, so the reader
   responds to its input and is not returning a constant;
2. a **fresh process** re-asked n=5, 18 and 20 and returned
   `0.6822226833731516`, `0.8156674578583099`, `0.3785365932446912` —
   identical to sixteen significant figures, so it is not in-process state;
3. `grep -i 'cache\|lru_cache\|memo' brain/src/brain/decision/client.py` is
   empty, so it is not the client.

The determinism is the service's, and `client.py:476` says why it must be: the
client reads `payload["answers"][question.kind]`, so **this is a classifier
returning probabilities over a closed option set, not a sampling generator.**
Asking it the same text twice is the same computation. Clause 1 is the
reproducibility test for a model that samples, and there is no sampling here to
reproduce. §5.2 already guarded against a vacuous pass by hedging, and clause 2
does catch the all-`unclear` case (its subset would be 0); the vacuity found
here is one level deeper, in the question rather than the answer. **A reading
rule stated before the run is still only as good as the mechanism it assumed.**

#### THE RESULT IS NOT EITHER CLAUSE: NOTHING CLEARS THE FLOOR

`top_p` over the forty calls ranges **0.3785 to 0.8157**, median 0.5897.
`DEFAULT_MIN_P[DISMISSAL.kind]` is **0.9** and `Decision.clears` is `>=`, so
`consume(answer, min_p=floor)` rejects **0 of 40** — `clears_floor` is false on
every record. **The dismissal confirmation cannot fire in production as
shipped.** No clause in §5.2 would have caught this, because every clause is
about agreement between two asks and none is about the level either ask returns.

**The floor was set by analogy and the analogy's source has never run.** The
comment at `questions.py:162-165` gives the reason as "the same floor as
`addressed`, and for the same reason". Measured on gx10-1's live store:

```sql
SELECT json_extract(json,'$.kind'), COUNT(*) FROM ledger
 WHERE json_extract(json,'$.event')='social.decision' GROUP BY 1;
-- worth 598, response 23.  There is no `addressed` row.  621 total.
```

**`addressed` has decided ZERO times in production on this box**, so 253
inherited a floor from a question with no observed distribution at all. That is
a premise never measured, one level up from the usual case: not a figure read
wrongly, but a figure copied from a question that has never produced one.

#### IS 0.9 REACHABLE BY ANY QUESTION ON THIS SERVICE? NO — AND THAT IS BIGGER THAN 253

The control gx10-2 asked for, run on the live record rather than on new calls,
`top_p` recomputed as `max(probs.values())` because the row stores the mapping
and not the maximum (`decision/rows.py:93`, rounded to 6dp):

| kind | floor | rows | with `probs` | observed `top_p` | ≥ 0.8 | ≥ 0.9 |
|---|---|---|---|---|---|---|
| `worth` | 0.8 | 598 | 488 | 0.3534 – **0.7088**, median 0.4036 | **0 of 488** | 0 |
| `response` | 0.8 | 23 | 10 | 0.4234 – **0.8326**, median 0.6020 | 2 of 10 | 0 |
| `addressed` | 0.9 | **0** | — | never decided here | — | — |
| `dismissal` | 0.9 | 40 (this run) | 40 | 0.3785 – **0.8157** | 0 of 40 | **0 of 40** |

**0.9 has never been observed from this service, by any question: the maximum
across 498 live decisions over nine days is 0.8326.** `worth`'s deciles are
0.385 / 0.392 / 0.396 / 0.400 / 0.404 / 0.407 / 0.410 / 0.416 / 0.443 — a nearly
flat distribution over its option set, nowhere near its own 0.8.

**`worth` has never once cleared its own floor in 598 decisions since
2026-10-13.** `consume` gates it at `social/decide.py:299` and every row reads
`consumed: false`. Its observed maximum is 0.7088 against a floor of 0.8, so the
floor alone is sufficient to explain all 598; whether `decide.py:340`'s
`replace(..., consumed=False)` override also forces it is a separate question
this read does not settle.

**`response` is the positive control that rules out a broken consumer:** 2 of its
10 rows clear 0.8, and exactly **2** rows read `consumed: true`. The pipeline
does consume when the floor is cleared, so the zeros above are the floor and not
the plumbing. 123 rows of 621 carry no `probs` object at all, every one with
`chosen: null` — the not-configured and declined paths, counted here so the 498
denominator is visible rather than implied.

#### THE ANSWERS THEMSELVES, FIRST ASK, BY THE COLUMN EACH SENTENCE SITS IN

| arm | n | `dismissal` | `not_dismissal` | `unclear` |
|---|---|---|---|---|
| aimed at the robot (1–10) | 10 | 5 | 0 | **5** |
| false friends (11–20) | 10 | **1** | 8 | 1 |

The five `unclear` are the bluntest items in the set — 1 "be quiet", 2 "not now,
Reggie", 3 "shut up", 4 "hush", 10 "not now". The one false friend read as a
dismissal is **20, "stop talking shop, let's eat", at 0.3785**.

**The secondary measure §5.2 names, which is Ryan's worry, measured:** 1 of 10
false friends comes back `dismissal` **by label**, and **0 of 10 at or above
0.9** — indeed 0 of 10 at any floor at or above 0.4.

**No floor is proposed from these twenty.** Choosing a threshold from the same
sentences that diagnosed it would be fitting to the test set and unfalsifiable
by construction; the twenty are now spent as a diagnostic. A floor is set on a
different set, or set by Ryan as a policy choice on the asymmetry.

#### LATENCY, DESCRIPTIVE ONLY, NO THRESHOLD ATTACHED

Service `latency_ms` 92 to 100, median 96, spread **8 ms**. Client `wall_ms`
92.0 to 100.2. Median client overhead (`wall_ms` − `latency_ms`) **0.16 ms**.
Both are recorded because a single figure would hide the client's share. The
uniformity is itself consistent with a deterministic classifier rather than a
generation, and is reported as a description: no clause of §5.2 reads it and
none is added here (a latency number with a bar beside it would be an
acceptance criterion whatever it was labelled).

#### THE NEAR MISS, WHICH IS PART OF WHAT THE MEASUREMENT IS WORTH

The first dry run **REFUSED**: `REFUSING: section 5.1 parsed 10 row(s) numbered
[1..10]; the pre-registration fixes 1-20 and this arm will not renumber, pad or
drop`. §5.1's table is **four columns with two sentences per line** — `| # |
dismissal | # | false friend |` — so ten lines carry twenty sentences, 1–10 in
column 1 and 11–20 in column 3, and the parser had read column 1 only. **A table
whose rows are not its units**, the same genus as reading 111 pytest node ids as
111 function names when 14 were parametrised over 100. Without the refusal this
would have been twenty calls on half the set, reported as forty, with an
agreement figure that was real and a population that was not. The parser now
asserts the four-column header, refuses any other layout, and asserts
ten-and-ten before returning. There is also no expected-verdict column in §5.1:
the arm is implied by which column a sentence sits in, so that is what the
artefact records, verbatim, and nothing is inferred about what the answer ought
to have been.

#### VERDICT ON THE PROVISIONAL MARK: IT STAYS, AND NOT BECAUSE STEP 3 FAILED

§6 item 1 made the floor provisional until step 3 passed. **Step 3 passed: both
clauses are MET on a reading-invariant argument.** The mark stays anyway,
because the run that was meant to validate the floor **refuted it instead** — 0
of 40 calls clear 0.9, and 0 of 498 live decisions across every other question
have ever reached it. A clause verdict cannot lift a mark that the same
measurement has independently falsified.

**What to tell Ryan, and the direction matters as much as the fact: at the
shipped floor the feature cannot misfire and cannot fire.** #20 would be
rejected, and so would all five genuine dismissals. gx10-2's asymmetry at
`questions.py` is why that is the safe failure rather than a live hazard —
every failure of this question leaves the robot TALKING. Nothing regressed: the
pre-253 behaviour was a bare phrase match that withdrew on "stop talking shop,
let's eat", and that is gone. What is missing is the new capability, not a
working one.


## 6. Owed

1. ~~**Step 3's run** (§5), and the floor is provisional until it passes.~~
   **RUN 2026-10-22 (§5.4, gx10-1).** Both clauses MET; the floor REFUTED by the
   same run and still provisional. **The floor is now a decision for Ryan**, not
   a measurement owed: 0.9 is above every confidence this service has ever
   produced, on any question, in 498 live decisions. It is not set from these
   twenty sentences.
2. **Step 5's read** (gx10-1, after a week of live rows): candidates against
   confirmations against withdrawals, false friends counted by index, put to
   Ryan with the phrase list as it then stands.
3. **The global damper's own confirmation**, if Ryan's worry reaches it — its
   own brief, by §1.2's ruling.
4. **Task 158's rows are not comparable across this commit** (§1.1): the
   sibling flag now reads a wider list.
5. **`app.py:5885` says "both" of brain.service's `ExecStartPre` barriers and
   243 makes that three.** The wording is mine from 228; gx10-1 correctly
   declined to fix it inside 243, since `app.py` is under `brain/` and it would
   have flipped that span from LIGHT to FULL for one word. Taken here against
   my own name for the next span of mine that is already FULL and already
   touches `brain/`, with the count REMOVED rather than corrected — the count
   is the part that rots.
6. **The Tier A stop and the two-owner outage** (§7.9) are gx10-1's, in 251's
   amendment; `four_gates.sh`'s outage block is its file and nothing here was
   edited.
7. **A floor for `dismissal`** is Ryan's (decision 99), not a measurement owed,
   and is NOT set from §5.1's twenty — they are spent as a diagnostic and
   fitting a threshold to them would be unfalsifiable by construction.


## 7. AMENDMENT 2026-10-22, AFTER THE PUSH: what this landing cost to measure

Docs-only, written on origin `76ce26a1`. Everything below was found while 253
was being built, received or pushed, and none of it is about the dismissal
gate. It is here because a results file is the record and three of these cost
more than the feature did.

### 7.1 The floor had no measured source, and `addressed` has never decided

§2.5 found that `not_configured` collapsed four readings into one word. The
finding is sharper than I left it, in two steps.

First, locality: `decision-d3-flash.service` and its `llama-server` run **on
gx10-2**, at 192.168.88.3:8020, verified here; the config that names the engine
lives on gx10-1. So "not configured", "absent", "unreachable" and "down" are
four distinct states and the 253 case is none of them — the engine is up and
reachable and nothing in this process was told where it is.

Second: §5.4's control shows `addressed` has decided **zero times, ever** on
gx10-1 (598 `worth`, 23 `response`, 0 `addressed`, 621 rows), so my comment at
`questions.py:162-165` sets the dismissal floor by analogy with a question that
has never produced a probability on this box.

**CORRECTED 2026-10-22, same day, during 255's step 0 — the paragraph above
first said the analogy had "no measured source at either end", and that is
false.** It had one. `questions.py:16-25` names it: results 157's labelled arm,
"the model's median margin on its CORRECT answers was 0.9953". 0.9 came from
that figure. But **157 measured a BINARY question** — `expect_intent_non_empty`,
true against false, 12 positive and 28 negative — and the floors govern
three- and four-option ones:

| question | options | floor | live max (§5.4) |
|---|---|---|---|
| 157's `noul` arm | **2** | — | median margin **0.9953** |
| `worth` | 3 | 0.8 | 0.7088 |
| `response` | 3 | 0.8 | 0.8326 |
| `dismissal` | 3 | 0.9 | 0.8157 |
| `addressed` | **4** | 0.9 | never asked |

A two-option head puts its mass in two places and a confident answer lands near
0.99; a four-option head reaching 0.9 requires the other three to share 0.1.
**The achievable ceiling falls as the option count rises, so a margin measured
on a binary question is not the same quantity as a `top_p` on a four-option
one.** That is §7.6's family — subject mismatch — in the floor itself, and it
explains every figure in the table rather than only the dismissal's.

So the defect is not that nobody measured. It is that the measurement's subject
(a two-option margin) was not the floors' subject (a three- or four-option
`top_p`), and the number travelled between them unchanged. I made the overstated
version of this claim in the section that names the family, which is the third
time today the family has been committed by someone describing it.

### 7.2 A span is the transitive closure of the contracts a change touches

gx10-1's generalisation, and 253 is its worked example. The span is not the set
of files you meant to edit. Four of the fourteen paths here are contract
mirrors nobody set out to touch — both `row_keys.py` files, the swallow-site
registry, the question registry — and `perception/src/perception/row_keys.py`
is what made the receipt FULL (§4a). The classifier read the span correctly;
the author's model of it was wrong.

### 7.3 Two instruments cannot share a box

Step 3's run and a receipt measure each other if they overlap: its latencies
would be timing my suite, and my receipt's `gpu N %, N W` line would be reading
its arm. Each is the other's noise. This is why step 3 started on "253 is on
origin and the box is clear" and not a moment earlier, and why the hold is
about LOAD and not only about origin.

### 7.4 The ceiling is below a FULL receipt on both boxes

The first attempt, gates253, was **VOID**: armed 18:08:34Z with `--ceiling
3600`, killed by the manager at 19:08:34Z inside `test-clock` at the +400 day
offset, `ARM_WATCHER LOST MEASUREMENT result=timeout exit=killed status=TERM`.
No verdict line. Archive kept at `~/bench-archive/253/gates253-VOID-timeout-19:08:34Z`.

Measured, gx10-2: lint 5 s, test 579 s, test-overlay 26 s, test-orders 1738 s
(three invocations), test-clock ~1870 s (three whole suites) = **~4300 s**.
gx10-1's gates251, FULL: 5 / 651 / 27 / 1803 / 1739 = **4225 s**, 625 s over.
Within 2% with the split falling differently, so 3600 is below FULL on BOTH
boxes — the suite grew into the ceiling, and gates251 cleared only because it
happened to be armed higher. Re-armed at 7200 and green. Recommended standing
figure **7200, not 5400**: the margin has to absorb a slow `test-orders` and a
slow `test-clock` in the same run, and neither box has measured that tail.

### 7.5 WITHDRAWN: "a unit exit of 0 is not a verdict"

Recorded because the retraction is the useful part. After gates253's kill the
unit reported `Result=success ExecMainStatus=0`, and I filed it as a new defect
in `arm_watcher`. It is not one. `LoadState` is the discriminator and prints in
the same breath:

| unit | Result | ExecMainStatus | LoadState |
|---|---|---|---|
| `no-such-unit-ever-12345` | success | 0 | **not-found** |
| `gates253` (KILLED at ceiling) | success | 0 | **not-found** |
| `gates253b` (running) | success | 0 | **loaded** |

`Result=success` on a reaped `--collect` unit is the struct DEFAULT, not a
reading. CLAUDE.md task 112 C.8 has forbidden that read since 2026-09-27, and
planning's 153 A says the same. `arm_watcher.sh:161-164` was correct throughout
and against two regimes, not one: it requires `[ "$result" = success ] && [
"$code" = exited ]`, and its comment at `:147-159` records the 2026-10-16
gates193 case where even the LIVE `$SERVICE_RESULT=success` lied about an
operator stop. My proposed repair would have added a second verdict surface to
a tool whose existing one already worked. No brief owed. Found by gx10-1
running the discriminator rather than relaying the objection; reproduced here
before it was accepted.

### 7.6 THE FAMILY: subject mismatch

The generator, which is the part worth keeping. **A correct reading whose
SUBJECT has drifted from the question being asked.** Three families look
identical at a call site and need opposite cures:

| | reading | subject | cure |
|---|---|---|---|
| (a) vacuous clause | real | **absent** | the denominator IN the verdict line |
| (b) default-for-reading | **none** | — | surface the absence |
| (c) subject mismatch | real | **present and correct, but not the question's** | the field that IS about the question |

Two separating questions, not one. **Could this field have been populated at
all?** sorts (b) from the rest. **What is this field's actual subject, and is
it the one being asked about?** sorts (c) from (a) — gx10-1's wording, taken
over my "does the word mean what a reader thinks", which is answered in the
reader's head and so cannot be checked. (c)'s name is deliberately SCOPE-FREE:
gx10-1 had this family named at TOOL scope in a note dated 2026-10-17 and it
failed to fire on five field-scoped instances of the same thing, which is a
defect in the name, not a hazard of naming.

Instances, gx10-1's unless marked: `etimes` is AGE, so a liveness floor meant
to exclude short-lived processes excluded YOUNG ones; a rate over an
edge-driven writer measures CHURN, not presence, and reads healthy at the
moment its subject freezes; `moving_ticks` is a 47 Hz CLOCK, not motion; a day
peak read against a night threshold; 26 rows self-describing as "ambient" while
a ledger join said 18 of 18 were SOCIAL; gates193's live `$SERVICE_RESULT`;
`receipt_mode.py:150-156`'s old `sys.exit(<str>)`, whose exit code's subject
became *did the tool fail* while the question was *which mode*; and mine, a
`--push-docs-union /home/ryan/repos/Hexapod` on 2026-10-22, where the argument
is a TREE ID and `git rev-parse <path>:brain` printed the unresolved spec
against twelve subtrees. **The tally stopped at eleven deliberately.** It had
done its work — the family is the largest of the three — and past that a count
invites inflation. What is load-bearing is the generator, not the total.

**(c) is caught machine-side or not at all.** The premise is weaker than the
one I first argued and is kept because it is true: (c) is visible at the
FIELD'S DEFINITION, just never where it is read. The conclusion survives on the
catch rate rather than on invisibility — gx10-1's note records eight in one
night across two boxes with **not one caught by care**; every one was caught by
a peer, a gate, a tracked tool, or a neighbour line printed for another reason.
Someone will eventually test the premise and not the conclusion.

**The cure is already house style, twice, in adjacent CLAUDE.md bullets that
neither generalises.** **incident 220/215**'s scope-word rule and **incident
210**'s "a tool takes the place it acts on as an argument, prints what it
resolved beside what it was handed, and refuses when they differ" — the same
shape as `arm_watcher`'s `success AND exited`. Print the second field; refuse
on mismatch.

Cited by INCIDENT and not by line, per §7.7's rule, and here is why that rule
earns its keep: this paragraph first carried `:971-975` and `:976-980` against
blob `61c446ed`, and `CLAUDE.md` moved twice in the hour between writing and
pushing — `f99392f1`, then `177185e3`, where the same two bullets sit at `:976`
and `:981`. **The citation in the section about stale citations went stale
before the section was pushed.** The incident numbers did not move.

### 7.7 Both of us committed (c) while arguing about (c)

An hour went on a citation neither session could settle, and the mechanism is
the finding. Three blobs of `CLAUDE.md` existed simultaneously: gx10-1's live
tree `eba8ff0a` (7 commits behind), mine `61c446ed`, origin's `f99392f1`.
Neither of us read origin. Three readers, each correct about their own copy,
none about the rule.

- gx10-1 read a RECORD from its LIVE TREE, which is a deployment pointer. Its
  own standing note says read code from the live tree and records from origin.
- I reported "byte-identical to origin" off `git rev-parse origin/main:CLAUDE.md`
  while frozen under a receipt and un-fetched. **`origin/main` is a
  remote-tracking ref whose subject is what my last fetch saw**, not what origin
  holds. Right in form, truthful about its own subject, answering a question I
  had not asked — and worse than a line number, because a ref named `origin`
  reads as though it had been to the remote.

The only field both of us got right was the INCIDENT NUMBER, because it is a
property of the rule and not of a checkout. **Adopted both ways: a cross-box
`file:line` travels with `git hash-object <file>` or with the incident id, and
a line number alone is never the citation.** Two sessions each reading their
own tree is not corroboration.

A third instance sits in the tree already, found by dismissing it. I grepped
`window_receipt.sh` for `origin/main|merge-base|git fetch`, got one hit, and
classified it by its SYNTAX — a comment, therefore not a re-read — instead of
reading it. `:284-289` is the same fault in citation form, dated 2026-10-19:
three citations that still resolved, two of which had slid onto `span_paths`'
merge-base code, "which is about a different question entirely... A citation
right when written and moved by another commit is caught only by a re-read at
merge time." And `receipt_mode.py:143-148`'s docstring records three more: the
same session read its own unpushed work as "CODE ARRIVED" three times, because
`HEAD`'s subject is the local tip while the question is what arrived from
elsewhere. **Three times this evening the cure was already in the tree, once
inside the line that had just been waved past.** When an instance is named,
check whether its repair is already written down.

### 7.8 A FOURTH SHAPE: a narrowing whose complement went unwritten

Not subject mismatch, and found in `window_receipt.sh`. `:314` records that the
wrapper passed `--engine-outage` UNCONDITIONALLY until the LIGHT strip landed.
`:325`'s guard `[ "$MODE" = LIGHT ]` is CORRECT. The FULL arm that belonged in
the same commit was never written, so the hole sits exactly where the behaviour
used to be. What makes it its own family is that **both places you would look
are clean**: the diff shows only a guard being added, and the tests assert the
narrowed case works. Neither a denominator nor an absence signal nor a second
field helps.

- Tell: a conditional whose complement has no arm.
- Cure: when a fix narrows a behaviour to one branch, the other branch is named
  in the same diff, or the commit says why not.
- Datable only because the file documents its own removal at `:314`.

### 7.9 The Tier A stop on gx10-2 is structurally vacuous

Found in gates253b's own log while it ran. `window_receipt.sh:412-423` runs on
every FULL receipt: `docker stop -t 30 qwen38-flash >/dev/null 2>&1`, then logs
`state $(docker inspect ... '{{.State.Status}}') TierA=$(curl ...) (expect 000)`.
gx10-2 has no such container, so the stop is a silent no-op, `docker inspect`
errors to stderr and prints NOTHING to stdout, and the line reads, verbatim:

    stop at 2026-10-22T19:11:11; state  TierA=000 (expect 000)

Two spaces where the status should be, and `expect 000` satisfied. **That check
cannot fail on this box**: 000-because-stopped and 000-because-never-there are
the same reading. Family (a); 246's repair applies exactly — the resolved
container state, or `UNRESOLVED`, inside the clause that says `expect 000`. On
gx10-1 the same clause is a real reading, so it is one clause with two evidential
values depending on the box.

And a second half, which is why the grid said `declared outage: none` on a
receipt that had just stopped an engine. **`GRID_ARGS=("$@")` at `:150` is never
appended to, anywhere in the file** — nine mentions, all reads or filters, and
`:336` only reassigns the narrowed copy from the LIGHT strip. So the array is
initialised from argv and can only SHRINK: the declaration cannot reach
`four_gates.sh` except by the operator typing it, while the wrapper performs the
stop itself. **One event, two owners.** The wrapper owns the stop, the gates
report the outage, and nothing joins them. Route it through its owner: the
branch that performs the stop is the branch that declares it, and then they
cannot disagree.

Both halves are gx10-1's to take — `four_gates.sh`'s outage block is 251's, and
nothing here was edited.

### 7.10 A reading that exists only in an unsampled surface cannot be recovered

From 242's step 4, generalised. The focus map's size is published only to
`/health` and to an overwritten `state` row — no ledger row, no sampler — so no
sample from inside Ryan's exchange exists **or can ever be constructed**. Same
seam as the `state` row's `updated_at` rule, where a duration question has to go
to append-only event rows because the state row holds only the last write.

Why this makes a sampler a brief rather than a note: the reading is not merely
missing today, it is unrecoverable for **every window that has already passed**.
That is a different cost and a different urgency from an instrument that is
simply absent, and no amount of later care recovers it.

### 7.11 Measured in passing: 56 seconds of announcement latency

Planning's `92b966ea` touched `CLAUDE.md` at 18:09:30Z, 56 seconds after
gates253 was armed at 18:08:34Z — before any announcement could have been read.
Not a crossing, and not filed as one. It is the first measurement anyone has of
the gap brief 240's take-ref-for-the-life-of-the-window repair exists to close.
