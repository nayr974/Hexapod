# 258: the inner life takes its time: memory search and web search to flesh out its curiosities

Box: **gx10-2** (`brain/mind_loop/inner_life.py`, `deliver.py`, `route_effects.py`,
`brief.py`, `loop.py`; `brain/tools/memory.py`). Brief:
`docs/tasks/258-the-inner-life-takes-its-time-memory-and-web-search-flesh-out-its-curiosities.md`.
Ryan's ask, verbatim: *"once we add the memory search tool, we should also nudge
the model to use memory search / web search during it's inner life when fast
response time is less critical, it can take the time to flesh out and refine its
curiosities or thoughts with detail"*.

Serves `docs/architecture/personality.md` **4.2** (research on its own) and
**4.1** (mulling). **No audit row moves on this push**: the prose in 4.2 was
already written by the planning session when the brief was cut, and nothing
the robot does changes until gx10-1 publishes. The knob table gains one row
(the two numeric knobs), which is the worker's half.

---

## 1. Step 0: what the premises hold, and the one the brief gets wrong

Read in the tree at `d2af892b`, 2026-10-23 06:2xZ.

**Holds.** `MAX_TOOL_CALLS = 4` is a ceiling the frame states
(`inner_life.py:219` pre-change), `PASS_TIMEOUT_S = 120.0`, the pass is offered
every tool behind `read_only=True` (decision 70, 177's wall), and the frame
already says "USE YOUR TOOLS … search your memory". `RESOLVE <curiosity> |
<source>` is the only grammar that touches a curiosity and it CLOSES one.

**The brief asks for the two knobs "in the allowlist form". That is a rule
about a BOOLEAN's polarity and has no meaning for a number.** `_on` against
`_flag` (CLAUDE.md, 2026-10-02) exists because a typo in `brain.env` must not
turn a knob ON; an integer knob has no on and no off. Taking the instruction
literally would have produced nothing, and the idiom one screen down
(`int(get(name, "8") or 8)`) has the failure the rule is actually about: an
unreadable value becomes **zero tool calls**, which is indistinguishable from
a model that chose not to search. So the equivalent property was built
instead — `_bounded_number` in `loop.py`: unset is the default, unreadable is
the default with a WARNING, and below the voice-adjacent figure is the default
with a warning, because a research budget smaller than the voice budget is a
typo and not a configuration. Both arms are driven.

### 1.1 The yield is the gateway's, and it has no exemption here

The brief's step 1 says "a pass yields to his voice as it does today (step 0
says how)". It does, and the mechanism is one function:
`gateway.abort_ambient`, called by `RunEngine.submit` via
`_abort_ambient_for`, which fires only for a turn at `USER_PRIORITY` (100) and
cancels in-flight calls with `tier == "a"` and `priority >=
AMBIENT_PRIORITY`. The pass is inside that set because `InnerLife.turn` sets
`wire_priority=AMBIENT_PRIORITY`, and it sets **no** `AMBIENT_EXEMPT_TAG` —
the past-prefill exemption has exactly two setters, `scheduler/nightly.py:238`
and `app.py:5113`, neither of them this faculty. So a research pass is fully
abortable and a longer one is not a longer hold on the engine against his
voice.

**What reading could not settle, and is therefore not claimed:** whether that
abort ends the whole pass or only the in-flight tool iteration. `AmbientAborted`
is caught in `mind_loop/appraise.py` and nowhere in `turn/engine.py` or
`inner_life.py`, so the propagation is through the run's terminal rather than a
handler either file owns. It is left as a question rather than a sentence,
because the thing it would change — ten chances to re-enter after he speaks
against one — is exactly what the budget raise makes matter.

### 1.2 The store half of step 0 is gx10-1's, and my query was wrong

Step 0 asks three questions of the ledger. **gx10-2 has no `hexapod.db` and
must never have one**, so all three are gx10-1's; they were sent as counts
(no curiosity key listed, no text) with a `DETAIL` control column that must
read 0 before this landing.

**MY PREDICATE RETURNED ZERO FOR EVERY ROW AND SAID NOTHING.**
`json_extract(json,'$.at')` is REAL and `strftime('%s',…)` is TEXT; in
SQLite's type ordering a number is always less than text, so
`$.at >= strftime('%s','2026-10-16')` is false for all 444 rows. gx10-1 found
it, cast to `CAST(… AS INTEGER)` (1792108800) and re-ran. **This is the
blind-zero shape** — a reader that returns 0 because it cannot match, wearing
the clothes of a faculty that did nothing — and it is the exact fault
CLAUDE.md names for an epoch compared against a text column. It was in a
query I wrote to measure whether a faculty was inert. Had it gone unchecked
it would have "confirmed" that reading.

**The figures, all on the cast predicate, window 2026-10-16 onward:**

| | |
|---|---|
| passes | **251** (of 444 all-time) |
| `RESOLVE` written | **1** |
| `REMEMBER` written | 3 |
| `DETAIL` written | **0** — the control holds |
| `inner_life.resolved` rows | 1, agreeing with `with_resolve` by name and by key |
| passes carrying `$.ms` | 135 (the denominator is **not** 251; 116 are NULL) |
| pass duration | min 201 ms, **avg 23,025 ms**, max 120,140 ms |
| passes at or over `PASS_TIMEOUT_S` | **exactly 1** |
| his turns in the window (`runs`, `admission_priority=100`) | 1,558 rows, 526 with `total_ms`: min 93, **avg 4,967 ms**, max 71,432; ttft avg 1,153 ms |

### 1.3 WHAT THE MEASUREMENT SAYS ABOUT THE CHANGE I JUST BUILT

**Four calls and 120 s are not the binding limit today.** One pass in 251 hit
the ceiling. The average pass runs 23 s against a budget of 120, and writes a
resolution once in 251 tries. The faculty is not being cut off — it is not
using the room it already has.

So the honest prediction, written before gx10-1's week rather than after it:
**raising the ceiling alone should move almost nothing.** It is worth doing —
one pass in 251 was genuinely truncated, Ryan asked for the time to be
available, and the figure is now a knob — but a results file that presented
the budget as the fix would be claiming a lever for a limit that binds 0.4%
of the time.

The levers that can actually move the number are the other two:

* **The frame's wording.** The model is told to take the time, and told that
  `recall_memory` exists as a tool it can choose — which it could not be told
  before 254, because "search your memory" meant the automatic recall block.
* **`DETAIL`.** `RESOLVE` is 1 of 251 and that may be the correct rate: most
  questions are not answered outright by one pass. A grammar whose only word
  for a curiosity is "answered" cannot record a pass that learned something
  partial, which is what most research is. DETAIL is the line for the common
  case, and it is the one whose count should move first.

**Step 4 can now separate them**, which it could not before: the pass row
carries `research` and `max_tool_calls`, so a pass that had ten and used
three is distinguishable from one that had four and wanted more. If DETAIL
climbs while tool calls per pass stay near today's, the frame did it; if
duration climbs toward the new ceiling, the budget did.

One figure for that read: a pass averages **23.0 s against a user turn's
5.0 s**, 4.6x. The budget raise widens that to a ceiling of 300 s against
120, and the only thing standing between a long pass and his voice is
`abort_ambient` (§1.1) — which is why §1.1's unsettled question is the one I
would settle next.

---

## 2. Step 1: the budget follows the room, not the trigger

`research_budget(Readings) -> bool`, a pure function of the frozen readings so
both arms drive with no store and no clock.

**The obvious reading of "when nobody is in conversation" is "not the ENDED
trigger", and it is wrong in the direction that matters.** The pass that
follows a conversation is the one with something to be curious about, and by
the time it runs the conversation is over by construction — that is what
`scene_ended` means. What makes a budget unsafe is a turn the engine is
serving or about to serve, which is three fields on the scene row and has
nothing to do with why the pass was triggered. So the predicate reads the
room: `scene_runs_in_flight == 0`, `scene_speaking` false, `scene_onset_busy`
false, and his last turn at least `HIS_TURN_FADE_S` old.

**`HIS_TURN_FADE_S` is imported from `social/moment.py`, not restated.** It
already means "his turn is recent enough to matter" there; a second 120 in
this file would be two spellings of a number two faculties must agree about.

**A `None` reading is not quiet, and this is the one place in the file that
fails CLOSED.** Every other permissive read here (`since_his_turn_s`,
`_his_turn_in_the_conversation`) fails toward taking a pass, because the cost
of being wrong is one model call. The research budget's cost is ten calls and
five minutes of an engine that may be about to serve his voice, so it requires
positive evidence of quiet. The three `scene_*` Nones are "the row did not
carry it" and refuse; `since_his_turn_s is None` is "he has never spoken on
this store", which is evidence of quiet and is the one None written the other
way round. Each is driven as its own parametrised arm, because a conjunction
written as one `all(...)` passes a single assertion while being blind to four
of its five terms.

### 2.1 The frame states the budget it actually has

`FRAME` was a module constant interpolating `MAX_TOOL_CALLS`. Two budgets
would have made it two texts differing in one integer and one paragraph — the
two-spellings fault on the one surface where a divergence is invisible until
the model acts on the stale half. It is now `frame(max_tool_calls, research=)`
with `FRAME = frame()` **derived** from it, and the number comes from the
argument in both arms. A frame that said four while `_pass` waited five
minutes for ten calls would be brief 255's inert floor wearing a different
hat: a knob raised for nobody.

The research paragraph is Ryan's intent in his order — memory first, because
it is the cheap one and because until 254 "search your memory" meant the
automatic recall block, so the model could not choose to search again with a
different question. It names `recall_memory` by name.

### 2.2 The budget is read where it is spent

`InnerLife._budget(research)` is the one reader of both knobs and returns
`(calls, seconds)`; `_pass` spends them and `_frame_for` states them. A field
on `MindConfig` with no such reader is the shape CLAUDE.md names twice and was
brief 255's whole finding. `getattr` with the module constant behind it —
this file's existing idiom for `mind.config` — so a test double built before
these two fields still gets the real default rather than a zero.

The pass's row now carries `research`, `max_tool_calls` and `timeout_s`. Step
4 reads that row for a week: without the ceiling on it, "tool calls per pass
went up" cannot be attributed to the thing that changed.

---

## 3. Step 2: `DETAIL`, and the field another writer was erasing

`DETAIL <curiosity> | <text> | <source>` adds to an open curiosity and leaves
it open. The measurement behind it is the 4.2 audit row (results 189 Part II):
`RESOLVE` 0 of 74 passes. A faculty whose only word for a curiosity is
"answered" writes nothing on every pass that merely learned something, and a
pass that read three articles and understands the question better than it did
had no line to say so.

**The text is the MIDDLE field and keeps its own pipes**: `partition` from the
left for the key, `rpartition` from the right for the source, so a finding
containing a pipe does not steal the source. A naive `split("|")` would have.

**Sourceless is refused, by RESOLVE's rule and more strongly.** An unsourced
RESOLVE closes a question; an unsourced DETAIL is KEPT and read back to the
next pass, so an invented one becomes a premise the robot reasons from
tomorrow. A DETAIL on a **resolved** curiosity is refused too, and comes back
as the same drop reason as a missing row, because to the pass's row they are
one finding: the model named a curiosity it could not add to.

`DETAIL` is in `INNER_LIFE_KINDS` and deliberately not in `SELF_EFFECT_KINDS`:
the foreground turn Ryan can hear parses the narrower set.

### 3.1 THE DEFECT THIS LANDING WOULD HAVE SHIPPED

`note_curiosity` — **both** of them, `route_effects.py` and the memory tool
through `_upsert_state` — builds a FRESH payload on every call and carried
only `first_seen` and `times` across. Every other field on a `curiosity.<slug>`
row is therefore dropped the next time the same question is noted.

That was invisible while those two were the only fields anyone added. It
becomes **data loss with no error and no row** the moment `details` exists:
four tool calls of research erased by the next mention of the same question,
with the pass's own row still counting the DETAIL it wrote. The pass would
have looked like it was working.

The fix is `CURIOSITY_CARRIED` in `tools/memory.py`, imported by both writers
— one owned set, not two carry-over lines a third writer has no way to
discover. It holds **only the fields copied verbatim**: `first_seen` and
`times` are COMPUTED from the old row, so a tuple listing them beside
`details` would be wrong about half of itself.

**Reverse-applied and reproduced**: with both carry sites removed, the two
arms (one per writer) fail with `KeyError: 'details'` and the other 36 pass.
Restored, 38 pass.

### 3.2 What reads it back

`brief._hooks_line` renders the newest detail under the question. A detail
nothing reads back is a write-only field: the next pass would search the same
question again and the conversation would never show that the robot had
looked. One line, bounded like the question beside it, and the empty case is
driven first — a curiosity with no details renders exactly as it did.

The row's bound is `DETAILS_KEPT = 6`, newest kept, in `tools/memory.py` with
the row's other grammar: the bound is a fact about the row, not about this
faculty, and a second writer must not be able to choose a different one.

### 3.3 The ledger row carries the length, never the text

`inner_life.detailed` carries `chars` (the length), `kept`, the key, and the
**source whole** — a URL or a tool name, which is what an audit of "did it
really look it up" is about. Asserted by a test that puts a distinctive string
in the text and greps the whole row for it.

---

## 4. Step 3: the tests

`tests/rules/test_inner_life_research.py`, 38 arms. Every curiosity is created
by calling a writer, never hand-written.

The budget both ways and per-field for the Nones; the floor tied to
`HIS_TURN_FADE_S` at and just under it; the frame's figure at 4, 10 and 7, and
`FRAME` asserted equal to `frame()`; the DETAIL shape parsed and six malformed
forms refused; the applier's routing and its drop count; accumulation, the
bound naming which entries survive, the refusals on missing and resolved rows;
the carry across both writers; and three end-to-end passes through the real
`RunEngine` with a scripted gateway — quiet, busy, and cut short — each
asserting the frame **off the request's own messages**, because a budget that
reached the builder and not the engine would pass every unit arm and change
nothing about what the model was told.

---

## 5. A finding the cut-short arm turned up, not fixed here

**A truncated stream can commit a half-written subject to the agenda.** The
pass reply cut mid-line at `IDEA tell him abo` still parses: 189 made the
moment optional (correctly), so a subject alone is a valid idea, and it
reaches the agenda — the one effect of a pass that can later be spoken to
Ryan. Reproduced in `test_A_PASS_CUT_SHORT_KEEPS_WHAT_IT_HAD_ALREADY_WRITTEN`,
which asserts the truncated subject is there rather than pretending it is not.

Not fixed under 258, and the reason is scope rather than difficulty: the fix
is a decision about **where** truncation is detected — the engine knows the
run was cut, the parser cannot — and it touches every faculty that parses
effects, not only this one. Recorded with its reproduction so it is not
rediscovered.

The same arm confirms step 1's last clause positively: a pass cut short
**keeps what it had already written**. The NOTE and the DETAIL both land.

---

## 5a. gates258 went RED, and the gate that caught it was the right one

The first receipt on this tree was **red on one test**:
`tests/contract/test_console_mind_views.py::test_is_pass_is_a_positive_predicate_over_every_row_shape_task_191`.
`sum-of-exits 2 over 2 gates: lint 0 test 2`.

**Nothing 258 touched was red.** The suite was green on every file in the
span, and the failure came from a contract test in a file this task never
opened — which is that test's own docstring doing exactly what it claims: it
enumerates the shapes `InnerLife._row` writes **by their keyword sets, read
off the writer by AST**, and refuses a shape nobody has named. 258 added
`research`, `max_tool_calls` and `timeout_s` to the pass row (§2.2), so the
pass's shape changed and the census printed its line and its new keywords
rather than passing on a bumped count.

This is the second time that enumeration has caught a landing it was not
written for (220 was the first, named in its own comment). It is worth
saying plainly: a `len(sites) == 5` would have gone green here, and the row
that reaches Ryan's chat as a thought would have carried three unjudged
fields.

**The fix is not the enumeration.** It is naming the new shape AND asserting
what `_is_pass` does with it, which is what the test demands in its failure
message. `_is_pass` is positive on `run_id`; the three additions are a
ceiling, a deadline and a boolean, none of them a run. Two arms drive that:
a research pass **is** a pass, and a DECLINE carrying the same three fields
(which `_row`'s `**extra` would happily write onto it) is **not** one.

**The second arm was mutation-checked rather than assumed.** With `_is_pass`
rewritten to `bool(row.get("run_id")) or row.get("research") is not None`,
the test fails; restored, the file is byte-identical and 35 pass. Without
that check the arm would have been a line that reads like a guard and holds
whatever the predicate does — the vacuous-clause shape from the 253 §7.6
family, in a test I wrote to close a gap.

## 6. What this does not do

Nothing in a pass reaches speech except through IDEA, as before. The budget
changes no gate, no refractory and no trigger. `curiosity.<slug>` rows are
still counted by prefix and never listed. The engine's own
`max_tool_iterations` (8) still bounds a run, so `MAX_TOOL_CALLS_RESEARCH` is
a ceiling the frame states and not a promise the pass can exceed — a point
worth gx10-1's attention in step 4, because a model asked for ten and cut off
at eight is a measurement about the engine and not about the model.

## 7. Owed

1. **The abort's granularity** (§1.1): does a voice turn end the whole pass
   or one tool iteration? It was an open question before the budget raise and
   is a live one after it — ten chances to re-enter after he speaks against
   one. The cheapest settling is a test against the real `ModelGateway`
   registry rather than more reading.
2. The truncation finding (§5), for a brief of its own if the planning
   session wants one.
3. `MAX_TOOL_CALLS_RESEARCH` and `PASS_TIMEOUT_RESEARCH_S` stay at the
   brief's 10 and 300 on the evidence in §1.3 — one truncated pass in 251
   justifies the headroom and nothing in the measurement argues for a
   particular size. Both are env knobs, so gx10-1's week moves them without a
   landing.
