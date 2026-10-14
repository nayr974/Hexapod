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

`RestScalar.asleep` (`turn/gates.py`): `enabled and (resting or depth > 0.0)`.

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
| `submit.pre_checks` | `rest_factor >= 1.0` | unchanged -- the POLARITY was always right; it was the factor that lied |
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

## 8. The arms

`tests/rules/test_rest_asleep.py`, 24 tests:

| section | what is driven |
|---|---|
| 1 | the partition over `PRIORITY`, with no remainder |
| 2 | the predicate at depths 0.0 / 0.25 / 0.5 / 1.0 and knob off; the forward through `Moment`; the constructor refusing a real `RestWatcher`; the AST read of `app.py`'s keyword |
| 3 | the refusal for EACH of the five robot triggers (parametrized): counter, row, no frame; at depth 0.5 too; an awake robot leaving no token; shadow recording and admitting; knob off refusing nothing |
| 4 | the three wakes that must still work: web, presence, and a voice turn going to gate 2's name-gate instead of this clause |
| 5 | the mood push held and counted at depth 0.5, pushing again when awake, and pushing when it has no reader at all (the fail-open direction); the s2.3 fade stretching and then silencing |
| 6 | the answer path and the act door silent AND still at depth 0.5, each with an awake arm through the same objects; the submit door at any depth with its factor on the row; the initiate row's factor, `None` when unsupplied |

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
- **The counter cannot move until Ryan next asks the robot to sleep.** A `0`
  in `/health.gates.asleep_refusals` is an instrument that has not fired, not
  a pass, and the publish step line says so rather than reading the zero as
  evidence.

## 10. Live

Not yet published: the publishing restart is gx10-1's. Its step line reads
`/health.gates.asleep` and `/health.gates.asleep_refusals` (empty until a
sleep), the first `social.submit` row's new `rest_factor`, and -- the one
reading that settles section 1 -- whether any `rest_asleep_refusal` row
appears after his next sleep request.
