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

## 6. Owed

1. **Step 3's run** (§5), and the floor is provisional until it passes.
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
