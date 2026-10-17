# Results 214: the reflection is handed the conversation it reflects on

Box: gx10-2 (the code and the tree census). Brief:
`docs/tasks/214-the-reflection-is-handed-the-conversation-it-reflects-on.md`.
**Serves `docs/architecture/personality.md` section 4.1** (mulling after a
conversation ends is thinking about WHAT WAS SAID; a pass that cannot see the
conversation is not that). Written 2026-10-17 on gx10-2, every stamp this
box's own `date -u` read in the same call as the sentence that quotes it.

Ryan, 2026-10-17 01:27Z, verbatim: *"Another example of a timestamp or prompt
issue missing conversation context. The robot was asked to reflect on a
conversation that just ended, but was again convinced that there was no
conversation"*.

---

## 1. Step 1: the census in the tree

Every block the ended-trigger pass's prompt is assembled from, read at
`brain/src/brain/context/assembly.py:1044-1215` (`ContextAssembler.build`,
the one builder) in the tree at `72115651`, with the two questions the brief
asks of each: can anything of the `reachy` conversation reach it, and in
which zone is it stamped.

| # | block | slot | can the `reachy` conversation reach it | zone of its stamps |
|---|---|---|---|---|
| 1 | the bootstrap prefix (decision 70's shared head) | `prefix` | no | none; no stamps |
| 2 | the history region | `prefix` tail (`:929`) | **NO, and this is the defect**: the region is PER SESSION (`assembly.py:885-887`) and the pass runs on `reachy-iv`, so it is the pass's own previous passes and their replies | the robot's, `history.line_stamp(at, ZoneInfo(self.tz))` at `:1370`, behind `BRAIN_HISTORY_LINE_STAMPS`; format `HH:MM` with a `--- day ---` marker |
| 3 | `## Now` | `now`, protected | no | the robot's, `render_now(stamp, self.tz)` (a zone NAME here; the assembler's `tz` is a str) |
| 4 | `## Room model (live)` | `room` | no (presence counts and names, never turn text) | none |
| 5 | `## Self (live)` | `self` | no | none |
| 6 | recall over the corpus | `recall` | **YES, and it was the only path** | the robot's, `recall.py:880`'s `render_stamp(hit.ts, tz)` with `tz=ZoneInfo(self.assembler.tz)` at `app.py:2374` — task 211's fix; before 211 this rendered UTC beside a local `## Now`, which is the half of Ryan's report about the stamps |
| 7 | the recap | `recap` | no (the SESSION's own last lines, so `reachy-iv`'s) | inherits the history line's |
| 8 | the directive | `user`, protected | no | none |
| 9 | `FRAME` | `system_context`, protected | **YES from this landing**, as the conversation block | the robot's, `render_stamp(at, tz)` with `tz=ZoneInfo(config.tz)` |

**The census's finding is row 2 beside row 6.** The model was told a
conversation had just ended and shown a history in which it had talked only
to system prompts, and the one path by which his words could reach it was
recall — a ranked, truncated, garnish-budget block that is not the
conversation and does not claim to be. The pass's conclusion was correct
reasoning from what it was given.

A second census fact, recorded because it is a divergence and not a defect:
**the conversation block and the history region spell the time differently
and agree on the zone.** History writes `HH:MM` with a day marker amortised
across the region; the block writes `render_stamp`'s `%Y-%m-%d %H:%M` per
line, because it has no day marker of its own and an exchange can cross
midnight. Both are `ZoneInfo(America/Vancouver)` from the same config value.

The STORE half of step 1 is gx10-1's and is not in this file.

---

## 2. Step 2: the pass is handed the conversation

`deliver.conversation_block(store, now, tz, ended_at, session_id)` renders
the exchange that just ended, and `InnerLife._frame_for` puts it in the
system position beside `FRAME` **for the ended trigger alone**.

### 2a. The brief named a span that does not exist, and what replaced it

Step 2 asks for the exchange "bounded by the scene's own conversation span
(its start and `ended` stamps from `scene.conversation`)". Measured in the
tree: `scene.conversation_block` returns exactly seven keys and
`rows.SCENE_CONVERSATION_KEYS` declares the same set — `state`, `ended`,
`runs_in_flight`, `speaking`, `onset_busy`, `since_last_turn_end_s`,
`muted`. **`ended` is a BOOLEAN and there is no start field at all**, and
the scene is a state row rewritten every tick, so no history of a
conversation's beginning exists anywhere to read. Reported to the planning
session as non-blocking with the decision below, which is this worker's to
make and is recorded here rather than exchanged.

Two derivations replace it, each from fields that do exist:

- **The END instant** is `scene.ts − since_last_turn_end_s`
  (`inner_life._ended_at`). Both are live and on the row the scene already
  writes every tick.
- **The START** is recovered from the turns' own gaps
  (`deliver.conversation_lines`): walk back from the newest turn while the
  gap to the previous one stays under `CONVERSATION_GAP_S`, stop at the
  first larger gap. A three-turn exchange renders three lines and a long one
  renders up to the ceiling. **That is a span and not the fixed count the
  brief rules out**, and the arm at section 4(b) is built to tell them apart
  on a fixture where a count-bound would pass.

### 2b. `CONVERSATION_GAP_S = 300.0`, argued and not picked

`scene.conversation_ended` treats the conversation as over once
`since_last_turn_end_s` passes `rows.ENDED_QUIET_S`, so a gap larger than
that is **by the scene's own definition** a different conversation. The
number errs long against that 25 s threshold on purpose — a pause is not an
ending — and erring longer still would pull in an earlier exchange and show
the model a conversation he did not just have, which is this task's failure
with its sign flipped. The arm at 4(b) drives exactly that case.

**The gap is measured between consecutive turns, not from `now`.** From
`now` it would be a window, and a window is a count wearing a clock: the
gate affords a mull when it affords it, so a pass that fires late would lose
the start of the very conversation it is about. The fixture in these arms
has the ending ten minutes back and every turn of the exchange outside a
300 s window from `now`; a window-bounded block renders nothing on it, and
`test_THE_GAP_IS_MEASURED_BETWEEN_TURNS_AND_NOT_FROM_NOW` is that mutant.

### 2c. The newest end of the span is bounded too, and the brief did not ask

Found while writing arm (b): the walk above finds a span's START and nothing
in it asks whether that span is the one the scene says just ended, so a
store whose last conversation was two hours ago would have had it rendered
under the head "the conversation that just ended". `conversation_lines` now
takes an `anchor` — the caller's instant for the ending — and returns
nothing when the newest turn is more than `gap_s` before it. `anchor`
defaults to `now` only because a caller with no scene has nothing better,
and the docstring says that `now` is the weaker bound for the reason in 2b.

### 2d. The attribution is now one owner, not two

`attribute_turn(row, text)` is extracted out of `grounding_block` and both
renderers call it. The logic is tasks 137 E2 and 163's: a `role='user'` row
written by one of the FOUR robot paths is not Ryan, and without it the inner
voice is shown the robot's own directive as something he said. It has been
got wrong twice already and its failure mode is putting words in his mouth,
which is why a second copy is a function call and not a convention.

### 2e. Step 2's STOP condition does not fire — verified at the writer

The brief says to stop if the system context is persisted anywhere, because
that would put his words into a second session's rows. Read in the tree:
`_persist_user_turn` writes `run.turn.text`, the USER position. The one site
that could persist a system context is `turn/rows.py:678`'s `directive`,
gated on `system_context_ours`, which is False at `turns.py:167` and **set
nowhere in any package**. Its siblings `directive_chars` (a length) and
`directive_sha` (a hash) write unconditionally, which is the sanctioned task
73 A.2 shape. The claim is asserted as an OUTCOME and not only as a reading
of the writer: arm (c) runs a real pass and censuses the `reachy-iv` rows
and the ledger for the fixture's own words.

---

## 3. Step 3: the frame's one line

`FRAME` gains exactly one line and nothing else changes:

> The lines above are the whole of your output: the speaking self's tags
> ([EMOTION:...], [LOOK:...]) belong to a turn somebody hears and never to a
> pass.

This is the contradiction the pass itself noticed and spent its thinking on:
the frame says it cannot speak or move, while the shared prompt head
(decision 70) and its own past replies carry the speaking persona's tag
grammar. `malformed_effects` already counts stray lines; this says which
lines are stray.

---

## 4. Step 4: the five arms, with their red-first evidence

`tests/rules/test_inner_life_sees_the_conversation.py`, 8 tests.

| arm | test | what it pins |
|---|---|---|
| (a) | `test_AN_ENDED_PASS_IS_HANDED_THE_CONVERSATION_IN_THE_ROBOTS_ZONE` | the lines, their order, the attribution, the robot's zone with the UTC spelling ABSENT, and the `ended 10 min ago` head |
| (b) | `test_THE_BOUND_IS_THE_SPAN_AND_NOT_A_COUNT` | an earlier conversation inside the count and outside the span is not rendered |
| (b) | `test_A_CONVERSATION_THAT_IS_NOT_THIS_ONE_RENDERS_NOTHING` | 2c's anchor: no recent exchange means no block, with the control below |
| (c) | `test_THE_HIDDEN_SESSIONS_ROWS_CARRY_NONE_OF_HIS_WORDS` | a real pass, then a census of every `reachy-iv` row and the ledger for the fixture's four lines |
| (d) | `test_A_MUTANT_THAT_DROPS_THE_BLOCK_OR_STAMPS_IN_UTC_GOES_RED` | the two one-argument mutants: no block, and the same block in UTC |
| (d) | `test_THE_GAP_IS_MEASURED_BETWEEN_TURNS_AND_NOT_FROM_NOW` | the span mutant: a window instead of a walk |
| (e) | `test_ONLY_THE_ENDED_TRIGGER_ASKS_ABOUT_WHAT_WAS_SAID` | quiet and briefing render no block, with the control below |
| (3) | `test_THE_FRAME_SAYS_THE_SPEAKING_SELFS_TAGS_DO_NOT_BELONG_IN_A_PASS` | the frame's one line |

### 4a. The red first, by reverse-apply

The fix was reverse-applied (`git checkout HEAD --` on the two source
files, the two `.py` snapshotted first and restored after), the arms run
against the pre-fix tree, and the files asserted back byte-identical by
sha256 and by `git diff --stat` against the reading taken before the arm.

```
sanity line, pre-fix:  grep -c conversation_block deliver.py -> 0
post-restore sha256:   a44093ac… deliver.py   e17078410… inner_life.py  (equal to before)
post-restore diff:     177 +/- deliver.py, 73 +/- inner_life.py        (equal to before)
```

**First run: 7 failed, 1 passed.** The one that passed was
`test_A_CONVERSATION_THAT_IS_NOT_THIS_ONE_RENDERS_NOTHING`, and it passed
for the worst possible reason: it asserted `context == FRAME`, which is what
the pre-fix code prints on every input. **An assertion of absence passes on
the defect it was written against.** The same shape caught
`test_ONLY_THE_ENDED_TRIGGER_ASKS_ABOUT_WHAT_WAS_SAID`, whose two
assertions (quiet and briefing render no block) are also vacuously true
pre-fix. Both arms gained a CONTROL in the same arm: the span arm then adds
an exchange inside the span to the same store and requires the block, and
the trigger arm requires the ended trigger on the same store to render one.

**Second run, after the controls: 8 failed, 0 passed on the pre-fix tree;
8 passed on the fixed tree.** That is the discriminating state, and the
first run is kept here because the reason the first version was weaker is
the finding.

The two reds that reproduce Ryan's defect directly, verbatim from the
pre-fix run:

```
E  assert 'the dripping kitchen tap is driving me mad' in "You are the robot's
   inner life: the thinking it does between conversations, for itself. …"
E  assert 'the dripping kitchen tap is driving me mad' in '[{"role": "system",
   "content": "--- system_context ---\nYou are the robot's inner life: …
   …"The conversation just ended. Think about what was said, and whether any
   of it is worth returning to later."}]'
```

The second is the whole report in one line: the request that reaches the
engine carries the directive asking about the conversation and no
conversation.

---

## 5. The token bound

The brief asks the worker to name the bound and read the pass's prompt size
before and after on the existing fixtures.

**The bound is `GROUNDING_TURNS` (12) lines of at most `GROUNDING_CHARS`
(200) characters each**, plus a stamp, an attribution and the head — so at
most 2,826 characters. Measured with the engine's own tokenizer on this box
(`models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/.../tokenizer.json`;
a count taken with another tokenizer is another measurement, results 172's
renderer note), with English filler rather than a repeated character —
`"w" * 200` tokenises at 1.9 chars a token and overstates the bound 2.6x,
which is the first figure this measurement produced and is not in the table.

| case | block chars | block tokens | `FRAME` chars | `FRAME` tokens | context chars | context tokens |
|---|---|---|---|---|---|---|
| worst case (the bound: 12 turns × 200 chars) | 2,826 | 752 | 1,631 | 380 | 4,459 | 1,133 |
| a typical exchange (6 turns × 120 chars) | 960 | 287 | 1,631 | 380 | 2,593 | 668 |
| the arms' own fixture (4 turns) | 346 | 136 | 1,631 | 380 | 1,979 | 517 |

So the pass's system context goes from 380 tokens to **668 typical and
1,133 at the bound**, an added 287 and 752. It is a tail block and the tail
budget is `TAIL_BUDGET_TOKENS`; the block is NOT protected, so under budget
pressure it is dropped before the directive and the `## Now` line, which is
the right order.

`GROUNDING_TURNS` is the ceiling the brief allows ("the old shape and a
ceiling at most"). It bounds the block's tokens; the SPAN bounds its
meaning. Both, because a two-hour conversation inside one gap is a real
shape and the pass's prompt is not the place to discover it.

---

## 6. Gates

```
uv run ruff check .                                            All checks passed
uv run --no-sync pytest tests/rules/test_inner_life_sees_the_conversation.py
                        -p no:randomly                         8 passed
uv run --no-sync pytest tests/rules/test_inner_life.py
                        tests/rules/test_mind_loop.py
                        -p no:randomly                         156 passed
uv run --no-sync pytest tests/rules/test_agenda_origins_declared.py
                        tests/rules/test_social_want_in_the_frame.py
                        tests/rules/test_inner_life_sees_the_conversation.py
                        tests/rules/test_promise_without_call_record.py
                        -p no:randomly                         43 passed (after 7a)
```

The receipt is section 7a (red, repaired) and section 8.

---

## 7. The audit row

**The 4.1 audit row moved** (`docs/architecture/personality.md` section 14),
and section 14's `Dated` line was re-dated in the same push. The note
records that the ended-trigger pass is handed the conversation it is asked
about, that the row's own history of "the faculty reads a real need at last"
now has a prompt to match, and that it is IN THE TREE and NOT YET LIVE until
gx10-1's next gated restart. The prose of section 4.1 itself is the planning
session's and is not touched here.

---

## 7a. The first receipt was RED, and both reds were this box's own pins

`gates214`, LIGHT, 2026-10-17T06:30:09Z -> 06:39:19Z: **lint 0, test 2 — 2
failed, 9,085 passed, 14 skipped, 13 deselected** in 543.82 s. The receipt is
a genuine red and not a void: `foreign=0` at every census, and the midgate saw
this receipt's own pytest on attempt 2 of 20 (`own-cgroup=2`), so the bracket
zeros are readings and not arithmetic.

**Neither red was 214's subject. Both were pins this box wrote for 213 three
hours earlier, and both failed in a way this repo's rules already name.** They
are recorded here rather than quietly fixed, because the interesting thing is
not the repair.

### The first: a pin on a `file:line` that 214's own edit moved

```
FAILED tests/rules/test_agenda_origins_declared.py::
       test_the_writers_found_are_the_ones_expected_and_the_walk_can_fail
E  {'inner_life': ['brain/mind_loop/inner_life.py:830']}
       != {'inner_life': ['brain/mind_loop/inner_life.py:820']}
```

213's AST walk over `Item(...)` constructions asserted the population as
`origin -> ["file:line"]`. Step 3 of this task added ten lines to `FRAME`, two
hundred lines above that writer, and the pin reported a line number that had
moved as though a writer had changed. **That is CLAUDE.md's stale-citation
rule in its birth case** — a citation taken from a pre-read of the file you
are editing, wrong before anyone else touches it — and the rule's own repair
is "never a fourth number: name the PINNED thing".

So the population is now `origin -> [file]` with the site COUNT asserted
separately, and the line numbers printed in the failure message. Nothing
discriminating is lost: a writer arriving, disappearing, moving to another
file, or a SECOND site appearing in the same file all still red. Only the line
number is out, and it cannot change meaning without also changing the file or
the count.

### The second: a grep that matched the docstring explaining the rule

```
FAILED tests/rules/test_social_want_in_the_frame.py::
       test_the_one_file_that_sets_it_true_is_a_test_and_drives_both_branches
E  ['tests/rules/test_inner_life_sees_the_conversation.py',
    'tests/rules/test_promise_without_call_record.py',
    'tests/rules/test_social_want_in_the_frame.py']
```

The arm exists so the `system_context_ours` exemption "cannot quietly become a
population", and it looked for the flag by SUBSTRING over `tests/`. It
therefore counted itself — the file that pins the flag names it — and went red
on 214's new test file for one docstring sentence explaining why that flag is
what makes this task's privacy claim safe. **A file that NAMES the flag is not
a file that SETS it**, and this is CLAUDE.md's "a grep denominator can match
the docstring that explains the rule", committed inside the test written to
pin the rule, with the correct AST discriminator already in the arm
immediately above it in the same file.

The arm now finds setters by that same AST walk (a `system_context_ours=`
keyword or an assignment to the attribute), reused rather than spelled a
second way, with the file count printed so a walk that parsed nothing cannot
read as "the exemption is gone".

### Both repairs were seen to fail

A planted test file that really does set the flag was dropped into `tests/`
and the repaired arm went red naming it, then removed and the tree checked
clean:

```
E  AssertionError: ['tests/rules/test_promise_without_call_record.py',
                    'tests/rules/test_zz_planted_setter_delete_me.py']
```

The other half — a file that only mentions the flag must NOT count — is driven
by 214's own test file, which sits in the tree doing exactly that and is
green. For the first pin, the walk's planted-writer arm was already there and
still passes.

**The honest reading of this section**: a cheap LIGHT receipt caught two
defects in instruments, nine minutes after they were committed, and neither
would have been visible to the files 214 touched. Both were written by the
author of the rules they broke. That is the record of 2026-10-15's entry —
"when a fault recurs in the hands of someone who knows the rule, the next line
is the tool that makes the form unreachable" — and in both cases the tool
already existed one arm away.

---

## 8. Receipt and publish

Brain code only, no `perception/` path, so **LIGHT** by `tools/receipt_mode.py`.

**gates214b GREEN and 214 IS ON ORIGIN at 2026-10-17T06:52:15Z.**

| | run 1 `gates214` | run 2 `gates214b` |
|---|---|---|
| tree | `c2fd5f07` | `27ffb2ab` |
| window | 06:30:09Z → 06:39:19Z | 06:42:23Z → 06:51:42Z |
| lint | 0 | 0 |
| test | **2** | 0 |
| suite | 2 failed, 9,085 passed, 14 skipped, 13 deselected, 543.82 s | 9,087 passed, 14 skipped, 13 deselected, 550.50 s |
| verdict | `sum-of-exits 2 over 2 gates` | `sum-of-exits 0 over 2 gates` |
| census | `foreign=0` throughout; midgate saw its own pytest | `foreign=0` throughout |
| nvrm | 0 in window, 1,700 since boot by the same `--since` | 0 in window, 1,702 since boot |

**The two runs reconcile exactly: 9,085 passed + 2 failed = 9,087 passed.**
That is the figure that says section 7a's repairs were repairs and not
deletions — a pin removed rather than fixed would have landed at 9,085, and
the two numbers are only one test apart each, which is where a quiet deletion
would hide.

Landed by `merge-base --is-ancestor` after a fetch, and **not under the hashes
announced to gx10-1**, because the rebase onto `8c9fc5f1` renamed both
(`7ef0b03f`→`de04d741`, and the second commit kept `e96624fc`):

```
de04d741  214: the ended-trigger pass is handed the conversation it reflects on
e96624fc  214's receipt red: two 213 pins repaired at the pin, not the number
tree 27ffb2ab4273059c6b008fd70f16f0b2015eeab0   (the tree gates214b certified)
```

The run-2 announcement was sent per RUN and not per task, superseding run 1's
06:59:37Z due time with 07:03:55Z against a new tree, which is the correction
this box made against itself on 2026-10-15. gx10-1 confirmed before run 1 that
no receipt was running there and held its 212 code push throughout; it closed
at 06:51:42Z against a 07:03:55Z ceiling, so gx10-1's 08:00–12:00Z circadian
band kept a clear hour and its pre-214-tree fallback was not needed.

Announced per run to gx10-1 directly with its tree and its due time, and the
due time carries the union suite's own run and not the receipt's ceiling
alone — the correction this box made against itself on 2026-10-17, after an
announcement built from the ceiling was overrun by nine minutes and landed
by luck.

gx10-1 publishes at its next gated restart after 211 and 213, names the
passengers from the span's diff, and reads the first ended-trigger pass
after it: its effects by kind and whether it produced an IDEA, never text.
