# Results 171: asleep means no initiative

Box: gx10-2 (the fix). Brief: `docs/tasks/171-asleep-means-no-initiative.md`,
with gx10-1's step 0 root cause and the planning session's ruling on it.
Results of gx10-1's own measurement are its section 0, quoted below from its
report. Ryan's word: RYAN-DECISIONS 67.

## 0. What Ryan said

2026-10-14 08:1xZ, verbatim: *"there's a bit of a conflict with the autonomy
pressure, I asked the robot to sleep and it put itself to sleep, but then it
woke up and asked me a question a few minutes later. While asleep, it
shouldn't wake up to act, besides when a new person is detected or if woken up
through it's wake up logic (by noise or speech)."*

And 08:3xZ: *"it also shouldn't make bids for attention (brightening its eyes
or moving) while asleep, sleep should supress those things"*.

## 1. The root cause, measured by gx10-1 on the store

`app.py` built `Moment(self.store, relay=self.gaze_relay,
rest=self.rest_watch)` -- **the WATCHER** -- and `moment.py` read
`getattr(self._rest, "depth", 0.0)`. `RestWatcher` has no `depth` (verified
independently here by an AST walk of the class: properties `[]`, and the only
`self.*` names containing the word are `last_depth` and `_row_depth`;
`hasattr(RestWatcher, "depth")` is False). So `rest_factor()` returned **1.0
at every depth**, from the first day the class existed, and
`submit.py:140`'s resting door -- `float(rest_factor) >= 1.0`, i.e. open --
was permanently open.

gx10-1's figures, which it measured and this box did not re-derive:

| reading | value |
|---|---|
| `social.submit` rows all-time | 1,951 |
| ... with `resting` in `shut` | **0** |
| `shut` census | `["tts_down"]` 1,857, `[]` 93, `["speaking"]` 1 |
| `social.openness` rows | 403 |
| ... ever carrying `OPENNESS_RESTING` | **0** |
| delivered remarks while `body.rest` read `resting: true` | 3 of 93 |
| `rest_factor` on ledger rows | **0 of 1,618,285** |

The episode, located by the `rest` tool call (3 of 506 all-time, two of them
that day) rather than by adjacency: his sleep request at 08:16:20Z, the tool
at 08:16:25Z, asleep at 08:16:28Z (depth 1.0, mode enforce), a `proactive`
turn admitted at **08:17:57Z** (88.5 s later; the opening was an
`attentive_episode` from `attentive_hold`, not one of the three sources he
named) and 2,890 ms of speech at 08:18:13Z. It recurred at **08:28:50Z**,
nine minutes after a restart, with 3,210 ms at depth 1.0.

Two hypotheses were refuted rather than merely unsupported: the rest gate
never ran for it (`runs.gate` reads `gates:not-voice`; `turn/gates.py:1437`
returns before `_rest`; the gate's own trigger census is `voice` 3,977 of
3,977), and nothing woke it (0 turns, 0 perception wakes, 0 `person.enter`
inside the window, against non-zero all-time controls).

## 2. THE LESSON IS ABOUT THE DEFAULT, AND THE DEFAULT IS CORRECT

`moment.py:827-829` chose it deliberately: *"A missing scalar reads AWAKE
rather than asleep: the robot's default is to be available, and a reader that
treated an absent instrument as sleep would silence a robot nobody had put to
bed."* That policy is right and it is kept.

What broke is that **`getattr(obj, "depth", 0.0)` cannot report ABSENT**. The
fail-open default and the wrong-object case collapse onto the same value, so
"the scalar says depth 0" and "this argument has no depth at all" were spelled
identically -- and the one that means MIS-WIRED wore awake's own number. The
explicit `if self._rest is None: return 1.0` two lines above catches the only
absence the author imagined.

So the check moved to the **constructor**, which is the one instant the two
cases are still different:

```python
if rest is not None and not hasattr(rest, "depth"):
    raise TypeError("Moment(rest=...) needs the RestScalar (gates.rest) ...")
```

`None` is still accepted and still reads awake. A WRONG object now fails at
boot with one line instead of reading awake for four weeks. The reverse-apply
the brief asked for is `test_AN_OBJECT_WITHOUT_DEPTH_IS_REFUSED_AT_THE_CONSTRUCTOR`,
which constructs a real `RestWatcher` and requires the `TypeError`; the
read of `app.py` is `test_THE_APP_PASSES_THE_SCALAR_AND_THE_SOURCE_SAYS_SO`,
an AST walk asserting the keyword is exactly `self.gates.rest`, so a future
re-wiring to any other object is caught by a test and not by Ryan.

## 3. One predicate, and it lives where the state lives

`RestScalar.asleep` (`turn/gates.py`): **`enabled and resting`** -- full
sleep.

**DECISION 69 (the planning session's ruling on gx10-1's reading, 2026-10-14,
the default pending Ryan's own word) REVERSED THIS BOX'S FIRST CUT**, which
was `resting or depth > 0.0`, because brief 171 step 2 asked for any depth and
because `submit.py:139-140` documented its own door that way. The reason the
ruling is right is the reason section 9 now records: **that door had never
once shut.** `rest_factor()` returned 1.0 at every depth for the life of the
box, so `float(rest_factor) >= 1.0` was always open and the any-depth
semantics never executed -- 0 of 1,951 `social.submit` rows shut on `resting`.
A comment is not a precedent, and three doors switching on across the
20.2-minute dozing band would have been a behaviour he has never seen, in a
stretch `gaze_policy.py:205-219` itself calls "precisely the stretch he is
watching". His words reach sleep, not drowsiness.

So the line is the rest gate's own boolean, which is also what the gaze side
reads: **one notion of asleep in the tree** rather than two 20.2 minutes
apart, with the continuous scaling doing the work below it.

**IT WAS NOT ONE TOKEN, AND SAYING SO IS THE POINT.** The ruling called it one
token, and the predicate itself was. But `submit.py`'s door was a SECOND
EXPRESSION over the same quantity (`float(rest_factor) >= 1.0`), so changing
only the predicate would have left the speech door shutting at any depth while
the act and answer doors shut at full sleep -- two notions again, inside one
layer, which is exactly what the ruling set out to end. The door now takes the
PREDICATE (`"resting": not asleep`) and `rest_factor` travels beside it as the
row's telemetry, deciding nothing. That threads `asleep` through five
signatures -- `submit.pre_checks`, `submit.submit`, `l4.words`,
`perform.perform`, `perform._words` -- read once at the occasion in
`MomentTask._perform` and never re-derived, which is what brief 171 step 2
asked for in the first place.

Three readers disagreed before this -- `bid.py:316` called it resting only at
`rest_factor() <= 0.0` (depth EXACTLY 1.0), `submit.py:139-140` at any depth,
and the eyes and idle motion carry their own fades -- so a DOZING robot still
glanced, brightened and moved, which is what he saw. The predicate is on the
scalar because that object IS the rest state: `resting` is the hysteretic
boolean and `depth` the continuous sink, and asleep is either of them.
`resting` alone would miss the sink before the flip, which is the depth he saw
it bid at.

`Moment.asleep()` FORWARDS it rather than recomputing from `rest_factor`,
because a second expression over one quantity is how the three readers came to
disagree in the first place. Knob off reads awake, as `enabled` does
everywhere.

Every door now reads the one predicate:

| site | was | is |
|---|---|---|
| `bid.answer` (`bid.py:316`) | `rest_factor() <= 0.0` | `asleep()` |
| `bid.initiate` (the act funnel every rung 0-3 reaches) | `rest_factor() <= 0.0` | `asleep()` |
| the initiate drain (`moment.py:1892`) | `rest_factor() <= 0.0` | `asleep()` |
| `submit.pre_checks` | `rest_factor >= 1.0`, a second expression that never shut | `not asleep`, the predicate threaded in; the factor travels for the row |
| the mood push | no reader at all | `asleep` callable, its own counter |

**The s2.3 sleep fade is untouched and is the one motion that remains**: the
glance cadence stretches as the robot sinks (`rest_factor` divides: 32-80 s at
depth 0.5 against 16-40 s awake) and `render` returns None at depth 1, so
nothing is pushed at all -- not an Explore with a long period, which would
still be a moving head. The arms assert that the tick's own fade push is
allowed while an ACT's push is not, with the baseline taken AFTER the tick for
exactly that reason.

## 4. The wake set is data, and the partition has no remainder

`turn/states.py` gains `WAKE_TRIGGERS = ("voice", "web", "presence")` and
`ROBOT_TRIGGERS = ("inner_voice", "iv_proposal", "proactive", "ritual",
"iv_proposal_deliver")`, beside `PRIORITY`.

**Declared, not derived.** `ROBOT_TRIGGERS` could be computed as `PRIORITY -
WAKE_TRIGGERS`, and then a sixth trigger would join it silently, which is the
opposite of what the brief asks for. `test_THE_TRIGGERS_PARTITION_WITH_NO_REMAINDER`
asserts they are disjoint and that their union EQUALS `PRIORITY`'s keys, so a
new trigger reds there and has to be placed by hand.

The literal is why this was never considered: task 43 Part B.1 added
`presence` to `("voice", "web")` for the arrival wake, and nobody asked what
the other four triggers did at that line.

**`proactive` does NOT join the wake tuple** (the ruling): a robot-origin
trigger must never wake the robot.

## 5. The asleep refusal, and where it had to go

A robot-origin turn arriving while the gate is asleep is refused with
`rest:asleep:<trigger>`, counted per trigger on `/health.gates`, with no
sound and no frame.

**It sits ABOVE the `gates:not-voice` return, which is the whole point.** The
three gates are voice-only by design (`engine.py:777`), so the 08:17:57Z turn
met no gate clause at all -- a backstop below that return is not one. Shadow
mode records and admits through `_apply`, like every other clause, and the
knob off refuses nothing.

It writes **its own ledger event**, `kind: "rest_asleep_refusal"`, and not a
`kind='gate'` row: a gate row here would be the first one in the store whose
`trigger` is not `voice` (3,977 of 3,977 today), so every census built on that
population would change meaning under the same name -- the
instrument-arriving fault. `_write_gate_row`'s own `trigger != "voice"` return
would otherwise have denied the refusal any row at all, and a refusal whose
only trace is a counter in a live process is lost at the next restart.

`_asleep_ruling` returns `None` -- not an open `Ruling` -- when the clause has
nothing to say, so no token joins the trace of an ordinary non-voice turn and
the `gates:not-voice` population stays comparable.

## 6. The quantity every social decision depends on now has a row

`rest_factor` is written on every `social.submit` row (delivered or refused)
and on every `social.initiate` row, declared in `SUBMIT_ROW_KEYS` and
`INITIATE_KEYS`. A number, ours.

It is `None` and **never 1.0** when no caller supplied one, so "nobody
recorded it" cannot be read as "awake" -- which is the exact shape of the
fault this field exists because of.

## 7. ELEVEN TEST FILES CARRIED A DOUBLE THAT COULD NOT SEE THE BUG

This is the part worth keeping. Every social test file had its own

```python
class _Rest:
    def __init__(self, depth: float = 0.0) -> None:
        self.depth = depth
```

which is the stub-is-a-second-speller fault CLAUDE.md records against `Match`
("every stub now builds from the real class"). It cost exactly what that rule
predicts: `RestScalar.asleep` arrived, no double had it, `Moment.asleep()`
read False through all of them, and **three tests named for refusing an act
while resting went green over a robot that believed it was awake** --
including `test_no_act_while_RESTING_and_it_is_read_from_the_scalar`, whose
docstring says "the same in-process scalar C1 reads".

The doubles are gone. `tests/conftest.py` gains `rest_scalar_at(depth)`, which
returns a **real `RestScalar`** with `w` solved from the depth through the
scalar's own formula, and `rest_sink_to(scalar, depth)` for a test that moves
the depth mid-test (`depth` is a property on the real object, so `w` is what
moves). Nothing in either helper re-derives `asleep`: that is the property
under test and it is read off the real object.

Two tests needed carrying rather than relaxing: one asserted `rest.depth =
0.0` and one `rest.depth = 1.0` on a double, and `depth` has no setter on the
real class.

## 7a. DECISION 69's REVERSAL MOVED FOUR TESTS THAT WERE NOT MINE, AND ONE FIXTURE
## THAT WAS REACHING A SLEEP THAT DOES NOT EXIST

Four pre-existing tests encoded the any-depth door, and each one is worth
naming because each had been passing over a door that could not shut:

* `test_social_submit.py::test_RESTING_refuses_at_ANY_depth_and_a_woken_robot_speaks`
  looped `rest_factor` over 0.0, 0.5 and 0.99 expecting a refusal at each. It
  is now `..._AT_FULL_SLEEP`, takes `asleep=True` for the shut case, and asserts
  the doze DELIVERS at every one of those factors with the factor on the row.
* `test_social_tts_probe.py`'s two arms passed `rest_factor=0.0` to mean
  "resting, so the probe is not called" and `rest_factor=1.0` for the open
  path; both now pass `asleep`.
* `test_social_l4.py`'s refusal-carried arm passed `rest_factor=0.0` for the
  same purpose.

**AND THE FIXTURE WAS WRONG IN A WAY THAT ONLY DECISION 69 COULD EXPOSE.**
`rest_scalar_at(1.0)` solved `w` from the depth formula, which lands on `w ==
rest_at` EXACTLY -- where `depth` is 1.0 and `resting` is still **False**, the
measure-zero point `gaze_policy.py:229-234` describes ("a float coincidence
... the guard is for correctness, not for a state the robot sits in"). While
`asleep` meant any depth that was harmless, because depth 1.0 answered True
through the other half of the `or`. The moment the predicate became `resting`
alone, every "asleep" fixture in the suite was AWAKE -- and the arms would have
failed in the honest direction, which is how it was found. The helper now puts
`w` strictly below `rest_at` (the live robot arrives there by decay, and the
golden suite's own `force_resting` uses 0.05 against a 0.15 band) and calls the
scalar's own `_recompute`, so `resting` is set by production's hysteresis
rather than by an assignment in a test.

## 8. The arms

`tests/rules/test_rest_asleep.py`, 24 tests:

| section | what is driven |
|---|---|
| 1 | the partition over `PRIORITY`, with no remainder |
| 2 | the predicate AWAKE at 0.0 / 0.25 / 0.5 / 0.99 and ASLEEP at full sleep (with `resting` read off the real object, not assigned), knob off awake; the forward through `Moment`; the constructor refusing a real `RestWatcher`; the AST read of `app.py`'s keyword |
| 3 | the refusal for EACH of the five robot triggers (parametrized): counter, row, no frame; **NOT firing in the doze** (decision 69's boundary, the arm that asserted the opposite first); an awake robot leaving no token; shadow recording and admitting; knob off refusing nothing |
| 4 | the three wakes that must still work: web, presence, and a voice turn going to gate 2's name-gate instead of this clause |
| 5 | the mood push held and counted while asleep, pushing again when awake, and pushing when it has no reader at all (the fail-open direction); the s2.3 fade stretching and then silencing |
| 6 | the answer path and the act door silent AND still while asleep, each with its awake arm AT DEPTH 0.5 through the same objects (the ruling's boundary, driven both ways); the submit door taking the predicate with the factor on the row; the initiate row's factor, `None` when unsupplied |

## 8a. A GOLDEN TEST ASSERTED THE BEHAVIOUR RYAN REVERSED

The whole tree found one red that neither the new arms nor the social suites
could: `tests/golden/test_gates_rest.py::test_final_spoken_run_wakes_silent_does_not`,
carried from RRRobot's own `test_rest_gate.py`. It forced the body asleep,
submitted a `proactive` turn, and asserted `stack.rest.w == 1.0` -- **the
robot acting in its sleep and waking itself by doing so**, which is exactly
what decision 67 reverses. After 171 the turn is refused before a run exists,
so `w` stays 0.05 and the test went red.

Carried, not relaxed, in three parts:

1. the first arm now asserts the REFUSAL in the file whose expectation moved
   (dropped, the sleeper unmoved at `w == 0.05`, the counter at 1, and **no
   history row**);
2. the finalize hook keeps a driven case, because it still has a real job: the
   body sinks DURING a run admitted awake (the decay is continuous and a reply
   takes seconds), and the FINAL reset snaps `W` back -- a robot that fell
   asleep mid-sentence must not be left asleep holding a finished reply. The
   arm submits a `web` turn, asserts `RUN_NOW`, forces the sleep AFTER the
   admission and its early wake, and reads `w == 1.0` at the terminal;
3. the silent-decline half moves to the same path and still never wakes it.

This is the whole-tree rule paying out: the change's own 24 arms were green,
the 919 social and rest tests were green, and the test that could disagree
lived in a directory the change never touched.

## 9. What this does NOT do, with the line

- **The proposer and deliver turns have no producer-side door.**
  `deliver.py`'s `proposer_turn` (`:672`) and its deliver twin are pure
  builders taking `store` and `now`; neither they nor `mind_loop/presence.py`
  read rest at all (`grep -n rest` on both finds only unrelated words). For
  those two paths the gate refusal is the door rather than the backstop, which
  is sound now that the refusal sits above the `gates:not-voice` return: the
  turn is refused before any run exists, so there is no speech and no history
  row. Threading the scalar into the mind loop would be the producer-side
  door the brief describes, and it is a follow-up rather than this commit.
- **`presence` is a WAKE trigger and keeps no door at all**, deliberately:
  "besides when a new person is detected" is his own exception.
- **The emotion tap has no rest reader and needs none for this fault**: it
  fires on a run's text (`body/emotion.py`), and a robot-origin run no longer
  exists while asleep. A voice turn wakes the robot before its run, so the tap
  on his turns is unaffected.
- **THE EYES AND THE HEAD ARE NOT REACHED BY ANY OF THIS, AND THE REASON IS A
  DOCUMENTED CARVE-OUT WHOSE PREMISE HIS AMENDMENT REVERSES.** Read
  independently by both boxes (gx10-1 raised it; this box read the same lines
  before its message arrived, and the two readings agree):
  `body/gaze_policy.py:730-742`, the per-poll tick, silences IDLE motion while
  resting -- `if resting and isinstance(policy, (Explore, Away, Orient)):
  return self._asleep(at)` -- and the `Explore` check-in arm at `:714` is
  gated on `self._rest()[1]` too, so the only face-moving path under Explore
  is closed. **`Follow` and `Glance` are in neither**, deliberately, and the
  docstring says why: *"`Follow` and `Glance` are NOT scaled and not silenced
  -- they are a face being tracked and a deliberate social act from L3, not
  idle motion, and neither was what Ryan was watching."* That carve-out was
  made while fixing a DIFFERENT complaint of his (the idle head wandering),
  and his 08:3xZ amendment draws no such line: he named eyes and motion
  without exempting tracking. So **an asleep robot still turns its head to
  follow a face**, and nothing in 171 reaches it: the refusal stops TURNS, and
  the gaze policy runs on the relay's own poll whether or not a turn exists.
  It is the same shape as section 8a's golden test -- a deliberate decision
  recorded in code, whose premise a later decision reverses -- and like that
  one it is not an accident to be quietly patched. **Put to him rather than
  chosen here**, because the trade is his and he has spoken on both sides: a
  head that freezes mid-track is the 27.449 s frozen-stare symptom of 168 and
  of his 2026-10-13 report, so "silence `Follow` while asleep" may reintroduce
  exactly that. The question is: asleep with a face present, does the head
  CENTRE and hold, return to the rest pose, or keep tracking?
- ~~**TWO NOTIONS OF ASLEEP SURVIVE 171**~~ **-- CLOSED BY DECISION 69**, which
  ruled the predicate at `resting`, so the social doors and the gaze side now
  read the same line. The reasoning stays because it is WHY the ruling went that
  way, and because the reversal is one token if Ryan rules the other way. What
  stood here first called the broad reading a defensible default; it was not,
  and the sentence that changes that is the one below about a precedent that had
  never executed. This
  task's predicate AS FIRST BUILT was `resting or depth > 0.0` -- any depth at
  all -- which was the brief's own instruction ("driven at depth 0.5 and
  asserted silent"); it is `enabled and resting` in the tree from decision 69
  on, and the present tense here was corrected on 2026-10-14 when gx10-1 found
  the same stale tense in `gates.py`'s own docstring at the publish. The
  gaze side uses `resting` alone, and `gaze_policy.py:205-219` reasons out why
  the two coincide THERE: `depth` reaches 1.0 exactly at `W == rest_at` and
  `resting` turns true exactly below it, with the idle motion scaled
  continuously to zero in between, so the gradient hands over to the stop at
  the same point. The consequence of the difference is sizeable and worth
  stating plainly: at the shipped tau the robot spends **20.2 minutes** in the
  band from `W` 0.21 to 0.15 (that file's own figure), awake and exploring by
  the gaze side's reckoning, and SILENT on every social bid by this one.
  The precedent for taking the broad reading is that the SPEECH door was
  already any-depth and documented as such (`submit.py:139-140`: "The gain
  clamps to <= 0 at ANY depth, so `factor < 1.0` is resting"), so 171 aligns
  the act and answer doors with the speech door that was already there rather
  than inventing a threshold. **BUT THAT PRECEDENT IS UNTESTED BY
  CONSTRUCTION** (gx10-1's correction, taken, and confirmed here from the
  mechanism rather than its count): the door has never shut, because
  `rest_factor()` returned 1.0 at every depth for the life of the box, so
  `float(rest_factor) >= 1.0` was always open and the documented any-depth
  semantics never once executed -- 0 of 1,951 `social.submit` rows shut on
  `resting`. So this is not "the behaviour we already had, extended to two
  more doors"; it is a behaviour nobody has observed, switched on across three
  doors at once, in a band his own 20.2 minutes of pre-sleep decay sits inside.
  His words -- "While asleep, it shouldn't wake up to act", and sleep "should
  supress those things" -- reach sleep and not drowsiness. The conservative
  alternative is `resting` alone, which would ALSO leave one notion of asleep
  in the tree instead of two: it is the predicate the gaze side already uses,
  with the continuous scaling doing the work below it exactly as
  `gaze_policy.py:205-219` argues for itself. gx10-1 leans that way and said
  so rather than hiding behind "his call"; this box had built the brief's
  ruling and recorded the disagreement, and the planning session then RULED for
  `resting` (decision 69). **One token in the predicate, and not one token in
  the tree** -- section 3 has the second expression that had to go with it, and
  every arm that drove depth 0.5 as asleep now drives it as AWAKE, which is the
  ruling's own boundary.
- **gx10-1's own gap, recorded here at its request** because it is in the file
  this task's predicate should have reached: its six promotion tests construct
  `Moment(` with no `rest=` at all, so they run the `self._rest is None`
  awake path and pin NOTHING about promotion while asleep -- and the promotion
  sets exactly `Follow` (`moment.py:322,326`, pushed at `:1280`), the policy
  the carve-out above exempts. Whatever is ruled, the test that must exist is
  one where the promotion happens at depth 1.0 and the assertion is about what
  reaches the relay.
- **The counter cannot move until Ryan next asks the robot to sleep.** A `0`
  in `/health.gates.asleep_refusals` is an instrument that has not fired, not
  a pass, and the publish step line says so rather than reading the zero as
  evidence.

## 9a. THE RECEIPT'S OWN CENSUS CANNOT SEE WHAT IT IS FOR (not fixed here)

Read off `gates171`'s output rather than found by it failing: every census
boundary printed `foreign=0 matched=0 own-cgroup=0`. The boundaries are
strictly BETWEEN gates (`four_gates.sh:434` before, `:436` the gate, `:442`
after), so our own pytest is never alive at a census instant, `matched` and
`own-cgroup` are structurally forced to 0, and `foreign = matched - own` is
arithmetically forced to 0. Of the three numbers, only `ps-lines` is a live
denominator and it counts a different population.

**The sharp part is that there is no positive control on the matcher.** The
`[ ! -x "$tool" ]` guard catches a missing script; nothing catches a script
that matches nothing, so a working matcher on a clean box and a broken matcher
print the same line character for character. And this instrument HAS failed
that way already: `box_census.sh:35-44` records that `python -m pytest` was
invisible because argv[1] is `-m`, a blind spot found by a receipt going wrong
and never by the census reporting anything unusual -- every census line
through that era read `foreign=0 matched=0` while certifying nothing about a
whole class of process.

The repair, agreed with gx10-1 and NOT taken in this window: one census taken
while a gate is RUNNING, which must ASSERT rather than print. During `make
test` our own pytest is live, so `matched >= 1` and `own-cgroup >= 1`; that
single reading proves the matcher matches and the cgroup comparison
discriminates, which is what the other ten silently assume. A mid-gate census
reading `own-cgroup == 0` means the matcher is broken and the receipt should
VOID. Neither box touched `four_gates.sh` during this hold: a change to the
receipt script inside a window it is certifying is the worst place for it, and
gx10-1 also corrected its own `gates168` message, which had reported "census
`foreign=0` at all ten boundaries" as evidence. It belongs with 162's
remainder, beside the skip reasons -- one column counted and never explained,
one counted and never demonstrated.

## 10. Live

Not yet published: the publishing restart is gx10-1's. Its step line reads
`/health.gates.asleep` and `/health.gates.asleep_refusals` (empty until a
sleep), the first `social.submit` row's new `rest_factor`, and -- the one
reading that settles section 1 -- whether any `rest_asleep_refusal` row
appears after his next sleep request.

## 11. The receipt, and the landing

`gates171b`, the UNION receipt (gx10-2, transient `--user` unit, absolute
path and `WorkingDirectory=/home/ryan/repos/Hexapod`, its first log line read
before it was called started): tree `13264c05`, HEAD `e8a7e280`, from
2026-10-14T09:42:32Z to 10:38:21Z.

```
RECEIPT end 2026-10-14T10:38:21Z sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
```

`dirty-lines-before 0`, `dirty-lines-after 0`, `anchored-FAILED 0` and
`anchored-ERROR 0` in every gate log, `nvrm-in-window 0`, and test-clock's
verdict read from its OWN `--check` line at all three offsets (`OK: the 5
known artefacts and nothing else`), never from `^FAILED`, whose expected
count in that log is five. Whole tree on that tree: 8,543 passed, 24 skipped,
2 deselected, 1 xfailed, exit 0; predicted before the run and unchanged by
decision 69, which added and removed no tests and only moved what existing
ones assert. The count reconciles as 8,514 + gx10-1's 29.

It is the SECOND receipt for this task. `gates171` was stopped at its own
unit (cgroup confirmed empty, log kept as `gates171-VOID-rebase-needed`)
because it was running on a tree that lacked gx10-1's 168 -- sixteen incoming
code paths including `moment.py` and `app.py` -- and a receipt on a tree that
will never be published certifies nothing. Stopping it early rather than
letting it finish saved about 45 minutes.

**Origin moved under the gates and the receipt SURVIVED by the docs-only
union route, not by a re-run.** `a48d135f..34698af6` arrived while the gates
ran: two paths, `CLAUDE.md` and `docs/HANDOFF-PLANNING-SESSION.md`.
`tools/union_check.py` rc=0 over 342 tracked files under `tests/` and
`tools/`, READ DEPENDENCIES 0; its two non-Python MENTIONS
(`tools/four_gates.sh`, `tools/push_gate.sh`) were read by hand and are
comment citations at eleven lines, no script reads either file. Then the
stronger assertion, the one the route turns on: `git diff --stat 13264c05
83c5d49a` is exactly those two docs paths, so the receipted CODE tree is
byte-identical to the published one, and `push_gate.sh --push-docs-union`
printed `same` for all eleven code subtrees before it pushed.

LANDED: `a2633e1a`, tree `83c5d49a`, 2026-10-14T10:40:32Z, by `git
merge-base --is-ancestor a2633e1a origin/main` after a fetch -- not the
push's exit code, and not `%aI`. Five commits over `34698af6`: `3c8c9c75`
task 170, `f443748f` task 171, `88d11819` the `BRIEFING_SOURCES` comment and
results 170 section 10, `b609fe8d` the predicate's recorded alternative and
section 9a's census finding, `a2633e1a` decision 69. The publishing restart
is gx10-1's; section 10's step line is still owed.
