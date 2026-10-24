# 260: the reply window is 30 s after the robot FINISHES speaking, and gaze decay waits for it

Box: **gx10-2** (social code). Brief:
`docs/tasks/260-the-reply-window-is-thirty-seconds-after-the-robot-finishes.md`,
amended twice by the planning session -- 2026-10-23 15:52Z on results 259
(departure hysteresis) and 20:07Z on Ryan's 20:04Z transcript, brief 261
(step 7, a name inside a dismissal). Serves
`docs/architecture/personality.md` **3.2** (openness) and **3.3** (answering);
the planning session moves rows 3.2 and 3.3 and writes the prose.

Ryan, 2026-10-23 15:2xZ (RYAN-DECISIONS 103, his words): *"I think this is too
agressive let's up this to 30 seconds after the robot has last finished
speaking (important that it's after the robot finishes speaking, not when it
starts speaking), and gaze dropping should only matter after this duration"*.

Nothing here touched the live brain store, no turn went to the robot's live
session, and no unit was installed or restarted. The publish is gx10-1's at
its next gated restart.

---

## 0. The answer, first

**The code already declared what Ryan asked for and did the opposite.**
`addressing.py:65-67` said the window "is measured from the END OF THE
ROBOT'S SPEECH" and `Addressing.spoke_at`'s own comment said it "is when the
robot's own speech ENDED". The only stamp was taken **before** `perform`
spoke. So 260 is not a new design: it brings the behaviour to an intent that
had been written down and false since brief 228 landed.

Four changes, in the order they matter:

1. `REPLY_WINDOW_S` 20.0 → **30.0**, with 103 quoted above 94.
2. A **new transition, `step_speech_ended`**, driven from the falling edge of
   the one speaking predicate. The start-of-speech stamp survives as the
   provisional base; the end re-stamps it.
3. `decay` and `departure` both refuse to close **inside the window after
   speech end**, and `departure` additionally needs `REPLY_WINDOW_S` of
   **continuous** absence (the amendment).
4. `best_f` 0.0 **with no key behind it is now None** at the producer, which
   is what makes `step_tick`'s already-written "an absent reading is not a
   low one" reachable.
5. **A confirmed dismissal now outranks the name** in `step_voice`
   (amendment 2). Ryan said *"Not now, Reachy."* and the robot answered.

---

## 1. Step 0: the AST census of `spoke_at` writers, before and after

The brief says "Census every writer by AST before changing one". Script:
`scratch`, run over `brain/src`, `body`, `console`, `base`; it counts three
kinds of write — the dataclass field default, a `spoke_at=` keyword on any
call (which is how both `Addressing(...)` and `dataclasses.replace(...)`
write it), and an attribute assignment `x.spoke_at = ...`.

**BEFORE (tree `fabf2d0d`, this change's parent):**

```
brain/src/brain/social/addressing.py:146  field default      spoke_at: float | None = None
brain/src/brain/social/addressing.py:505  keyword spoke_at=  spoke_at=now
brain/src/brain/social/addressing.py:509  keyword spoke_at=  spoke_at=now
brain/src/brain/social/addressing.py:572  keyword spoke_at=  spoke_at=None
brain/src/brain/social/addressing.py:609  keyword spoke_at=  spoke_at=spoke_at
brain/src/brain/social/addressing.py:721  keyword spoke_at=  spoke_at=spoke_at
-- 6 write site(s) in 1 file(s)
```

**AFTER (the working tree):**

```
brain/src/brain/social/addressing.py:166  field default      spoke_at: float | None = None
brain/src/brain/social/addressing.py:569  keyword spoke_at=  spoke_at=now
brain/src/brain/social/addressing.py:573  keyword spoke_at=  spoke_at=now
brain/src/brain/social/addressing.py:617  keyword spoke_at=  spoke_at=now
brain/src/brain/social/addressing.py:714  keyword spoke_at=  spoke_at=None
brain/src/brain/social/addressing.py:751  keyword spoke_at=  spoke_at=spoke_at
brain/src/brain/social/addressing.py:873  keyword spoke_at=  spoke_at=spoke_at
-- 7 write site(s) in 1 file(s)
```

**One site added, `:617`, and it is `step_speech_ended`'s.** No writer left
`addressing.py` and no writer was removed.

### 1.1 Three things the census corrects, two of them mine

**(a) The brief's "`spoke_at` has ONE production writer: `moment.py`
`_note_spoke(decision)`" names the TRIGGER, not the writer.** Every write is
in `addressing.py`. `_note_spoke` is one of the events that reaches one.

**(b) The brief's "`gates.py:2986` says the voice path set it" is FALSE, and
the brief's own instruction to verify each line is what caught it.**
`step_robot_spoke` has exactly one production caller —
`gates.py:note_robot_spoke`, reached from `moment.py:_note_spoke` — and the
voice path reaches `_opening` with its `spoke_at: float | None = None`
default taken (two call sites). **The reply path stamped nothing at all.**
The sentence at `gates.py:2986` is a comment describing the pre-228 world;
reading it as a statement about the tree would have sent step 2 to the wrong
file.

**(c) I first reported EIGHT write sites and the figure was wrong.** It was a
count of `spoke_at` MENTIONS in write-ish positions, and it included
`from_row`'s two local bindings (`spoke = None` and `spoke_at = ... float(spoke)`
at HEAD `:705` and `:718`-`:720`). Those are plain-name assignments that feed
`:721`'s keyword; they are not writes to a state. The AST census above counts
state writes and says 6. The correction is here rather than quietly fixed,
because an over-count of writers is the shape of error that makes a "both
paths" change look like two sites when it is one.

---

## 2. Step 2: the end-of-speech site, named

### 2.1 Both of the brief's "both paths" are ONE site

The brief asks for the re-stamp "on both paths: the robot-initiated act ...
and the reply to his turn (the turn engine's TTS completion)".

**They converge before either reaches the speech pipeline.** `remark_turn`
builds a `Turn` with `session_id="reachy"` and submits it through the same
engine, so the robot's self-initiated remark and its reply to Ryan are the
same kind of object by the time there is audio. Both therefore end at the one
falling edge of `VoiceSession._speech_pending()`, published by
`speaking_state.SpeakingWriter.note(False, ...)`. **Step 2 is one site, and a
second site would have been a second thing to keep in step.**

### 2.2 The mark the brief names is the one that cannot answer

The brief says "brief 228 step 4 named `speech_outcome` as the mark".
`brain/speaking_state.py`'s module docstring exists because that column
cannot answer this question: on the live driven path the first PCM chunk
arrives **0.41 to 0.59 s AFTER** the run's terminal, so
`driven.RunObserver.on_frame` writes `speech_outcome = 'silent'` on a reply
that has not made a sound yet (task 75 Part B, eight calls, every one). Eight
gist calls started inside a reply with 0.7 to 9.7 s of audio still to produce.
**The stamp hooks the speaking state, not that column.**

### 2.3 Why the hook hangs off `SpeakingWriter.note`, not the session's call sites

`gateway_voice/session.py` calls `_note_speaking` at three edges — the clause
enqueued, the reply drained, the reply cancelled — and `aclose` makes a
fourth. Hooking any of them would have been a list to maintain. `note` is
below all four and **already deduplicates**: "IT WRITES ONLY ON A CHANGE".
So one hook there is

* **one fire per reply**, whichever edge ended it;
* **correct for a barge-in**, which ends the sentence as surely as running
  out of clauses does, and at the instant Ryan interrupted;
* **covered for a fifth edge** somebody adds later, without anybody
  remembering to wire it. *A repair that removes the chance to forget
  outranks a rule that records we must not* (189, 192).

The callback is injected (`bind_speech_ended`), so `speaking_state` imports
nothing from `social/`; `Brain._bind_speech_end_stamp` wires it in
`Brain.start` beside `SPEAKING_WRITER.bind(self.store)`, and it resolves
`self.gates` at the call rather than capturing it.

### 2.4 What a `perform` that declines to speak does to the stamp: nothing, by construction

The brief asks for this explicitly. The answer is not a guard.

`_finish_turn` calls `_note_speaking(False, SPEAKING_REASON_DRAINED)`
**unconditionally** — including on a reply that produced no audio. **So a
hook placed at `_finish_turn` would have fired on a decline and moved the
base**, which is exactly what the brief forbids. The change test inside
`note` is what makes the decline a non-event: `_busy` was never True, the
call is counted as `skipped_unchanged`, and the hook is not reached. The
provisional base stands.

`tests/.../test_A_PERFORM_THAT_DECLINES_TO_SPEAK_DOES_NOT_MOVE_THE_STAMP`
asserts `skipped_unchanged == 1` alongside the stamp, so a future `note` that
stopped deduping could not leave the arm passing on a different mechanism.

### 2.5 Why `step_speech_ended` and not a second `step_robot_spoke` call

`step_robot_spoke` re-stamps only in OPEN; outside it, it routes to
`_opening`, which builds a **fresh** `Addressing` — new `since`, cleared
`token`, `overheard` zeroed, and (since 260) `absent_since` dropped.
Re-stamping an OPENING through it would restart the episode clock and wipe
the absence hysteresis of the conversation the re-stamp was meant to extend.

**And OPENING is the state that matters**: `window_left` returns None unless
`state.opening`, so the remark path — which leaves the state OPENING — is the
whole of the 15.3 s and 41.8 s faults results 259 measured.

From CLOSED the new step is a **no-op**. Opening a conversation off the end of
the robot's own audio is a different decision from the one 103 makes, and
this step does not quietly take it. One consequence, stated plainly: **the
voice reply path still gains no base from CLOSED**, because it never had one;
it gains one inside a conversation something else opened. That is the
pre-existing behaviour, not a regression, and it is the ruling 104 question in
section 5.

---

## 3. Step 3 and the amendment: the two closes that now wait

`decay` gains `and state.spoke_at is not None and not state.inside_window(now)`.
`departure` gains the absence clock: the first absent tick writes
`absent_since`, any present tick clears it, and only `REPLY_WINDOW_S` of
continuous absence closes — and never inside the window either. `mute` and
`dismissal` stay **immediate**: 103 is about the room's readings being noisy,
and a mute is a person pressing a button.

`absent_since` is on `as_row()` and in `ADDRESSING_STATE_KEYS`. **`from_row`
sets it to None**, with `since` and `spoke_at`'s reason: a monotonic stamp
from a previous boot is a reading of a different clock, not an older reading
of this one.

The absence branch is written **before** the window test and advances the
clock on a tick it then refuses to close on — otherwise a gap straddling the
window would restart its own timer for ever.

### 3.1 `best_f` 0.0 on a dropped track: the site, named

The amendment asks for "the site that turns 0.0-on-no-track into None, or
record why not". **It is `Moment.best_f_reading()`, new, read by
`_tick_addressing`.**

`Moment._best_f` is a bare `float` seeded 0.0 and **three different things
leave it there**: the ticks before the first one, a `load` (the moment row
carries no focus level, so a reload resets it), and `best_focus` returning its
documented `(None, 0.0)` — a roster in which no key held a level at all, which
is what a re-keyed track looks like the instant the old key is pruned and the
new one has nothing stored yet.

**The discriminator is `_best_who`, not the number.** `best_focus` takes a key
only on `f > 0.0`, so a named `_best_who` is exactly the case where some
present key holds a level. `best_f_reading` returns None when it is None.

It is a **named method and not a `getattr` default**, for the reason
`Moment.gaze_decision`'s own docstring gives: a getattr default over a
duck-typed object can never report ABSENT. The producer's old read was
`getattr(self._moment, "_best_f", None)`, whose default is **unreachable**
against the real `Moment` — and making it a method turned three tests red at
once, because the suite's `_Moment` double had been answering a question
production could not be asked. **The trap reached a test double before it
reached anything else.**

---

## 4. Step 4: the five arms, and what they do on the pre-fix tree

Reproduced with `fabf2d0d` checked out into a detached `git worktree` and
`PYTHONPATH` pointed at **its** `brain/src`. **The first attempt was
worthless and is recorded here because the failure mode is silent**: the venv
has `brain` installed editable against the working tree, so without that
`PYTHONPATH` the worktree run imported the *fixed* module and four of the five
arms passed vacuously. `addr.__file__` was printed to confirm the second run
resolved to the worktree. The worktree was removed before the receipt was
armed — a second pytest against the tree would void it.

```
F.FFF                                                            [100%]
4 failed, 1 passed in 0.37s
```

**(a) `test_260a_GAZE_DROPPING_INSIDE_THE_WINDOW_CLOSES_NOTHING`**

```
AssertionError: inside the window, decay closes nothing
assert Transition(frm='open', to='closed', reason='decay', who='id:Ryan',
                  token=None, chars=0, roster=None, overheard=0) is None
```

**(b) `test_260b_GAZE_DROPPING_PAST_THE_WINDOW_IS_STILL_A_DECAY`** — **passes
before and after, and is here for that reason**: the window delays the decay,
it does not remove it, and (a) on its own would be satisfied by deleting the
decay close altogether.

**(c) `test_260c_HIS_TURN_25_S_AFTER_A_TEN_SECOND_SENTENCE_IS_A_REPLY`** — the
robot starts at T0, finishes at T0+10, Ryan answers at T0+35, which is 25 s
after the sound stopped. Pre-fix the base was the start and the window was
20 s, so it had expired at T0+20:

```
AssertionError: assert 'silence' == 'reply'
  - reply
  + silence
```

This is the exact shape of the three turns brief 259 found.

**(d) `test_260d_AN_OPEN_CONVERSATION_THE_ROBOT_HAS_NOT_SPOKEN_IN_DECAYS_NOTHING`**

```
AssertionError: assert Transition(frm='open', to='closed', reason='decay',
                                  who='id:Ryan', ...) is None
```

**(e) `test_260e_A_DETECTION_GAP_IS_NOT_A_DEPARTURE_AND_A_REAL_ABSENCE_IS`**

```
AssertionError: one absent tick is a detection gap
assert Transition(frm='open', to='closed', reason='departure',
                  who='id:Ryan', ...) is None
```

Each arm quotes its own failure in its docstring. Fixtures take the gate's
clock; no arm calls `time.time()`; the producer arms drive the **event** (a
`note` on the speaking writer, a decision through `_note_spoke`, a scene
through the moment task) and never call a `step_*` function, which is this
file's own rule — a test that called the step would be the 228 bug reproduced
in the suite.

### 4.1 The pin that would have caught 228, extended

`test_EVERY_TRANSITION_FUNCTION_HAS_A_PRODUCTION_CALLER_OR_A_WRITTEN_REASON`
now requires six `step_*` functions and a production caller for each.
`step_speech_ended`'s is `gates.note_speech_ended`. A seventh arriving unwired
fails this rather than shipping green.

`test_THE_END_OF_SPEECH_HOOK_HAS_A_PRODUCTION_BIND_AND_IS_NOT_A_NO_OP` asserts
both halves: that `bind_speech_ended` changes `describe()["ended_bound"]`, and
by AST that `Brain.start` calls `_bind_speech_end_stamp`. A method a test
drives and production never calls is the same hole.

---

## 5. Step 3's question for Ryan: should `silence` close an OPEN conversation too?

**Not added; 104 is Ryan's.** What the tree does today, for the ruling:

An OPEN conversation **has no window at all** — `window_left` returns None
unless the state is OPENING — so `silence` never closes one. After 260 an OPEN
conversation with a `spoke_at` closes by `decay` once the window has passed
and his gaze is under the follow edge, by `departure` after 30 s of continuous
absence, by `mute`, or by a confirmed `dismissal`. **If he is sitting there
looking at the robot and says nothing, it stays open indefinitely.**

The case for adding it: symmetry with OPENING, and an open conversation is a
claim on the robot's attention. The case against, and the reason it is not in
this change: the failure that leaves the robot listening is the one he can
correct by saying something (RYAN-DECISIONS 98's reasoning), and 103 moved in
exactly that direction twice in one sentence.

---

## 6. Step 7 (amendment 2): a name inside a dismissal is not an opener

**The sentence is Ryan's, said at 20:04Z on 2026-10-23: "Not now, Reachy."**
Driven against the real matchers here, it hits both clauses --
`dismissal_candidate_in` returns **1** and `name_token` returns **"reachy"**.
Clause 2 was the name and clause 3 the confirmed dismissal, so an utterance
carrying both opens by `name` and the dismissal clause is never reached.

### 6.0 CORRECTION: the reorder is right, and it is NOT why the robot answered

**This section first said the clause order is what let the robot answer him.
That is false, and gx10-1 measured it** (results 261 section 2g, 20:24Z, the
live store). It is recorded here rather than quietly amended because the
brief's own amendment makes the same inference -- "his natural phrasing is
exactly this case" -- and a reader who takes either at face value will
believe a fault was repaired that was never the one that fired.

The confirmed-dismissal clause in `step_voice` needs
**`dismissal_confirmed`** (`addressing.py:398` at `8f22b324`, `:473` in this
tree -- see 6.1 on why these are written with a tree beside them), and on
2026-10-23 it was
**False on both candidates**. The engine WAS asked and it answered `unclear`
both times: p=**0.4668** for "Not now, Reachy" and p=**0.5125** for "Be
quiet", against a 0.55 floor. `social.dismissal` is **2 rows all-time** and
both are in that window. So `step_voice` reached the name clause in either
order, and the reorder would have changed nothing that evening.

**And the floor is not the operative refusal either**, which matters because
moving it is the obvious next suggestion and it would buy nothing:
`DISMISSAL_WITHDRAWING = frozenset({DISMISSAL_YES})`
(`decision/questions.py:159`, read here), and `consume` tests the floor and
then the acting set -- so `unclear` cannot be consumed **at any floor**. The
module says so itself at `:156-158`: a hedge and a denial "take the same path
as no answer at all, which is the path that leaves the robot talking."

**What amendment 2 actually is, then: a LATENT fault, fixed before it fired.**
It bites the first time the engine confirms a dismissal in a sentence that
also names the robot -- which is the ordinary way to say it, so the first
time is a matter of when, not whether. That is a good reason to land it and a
bad reason to call it the repair of the observed symptom. **Why the robot
answered "Not now, Reachy." is brief 261's subject and not this one's.**

**Latent is not hypothetical, and that is the case for landing it.**
Addressing somebody by name while telling them to stop is ordinary English;
the sentence that carries both is the normal way to say it, not a rare one.
Ryan has now used that shape twice in one evening, and the only thing
standing between it and the fault is an engine that happened to hedge. The
clause that ends a conversation now outranks the clause that starts one.

**Only a CONFIRMED one wins.** An unconfirmed candidate still falls through
to the name, unchanged. 253 put the engine between a candidate phrase and a
close for Ryan's own reason under 98 -- *"I'm worried these words / phrases
will get caught out of turn"* -- and a name in the same sentence is evidence
**for** the conversation, not against it.

**`_close` gained a `token`.** The amendment asks for it and the reason is
legible: without it a dismissal that named the robot is indistinguishable on
the surface from one that named nobody, and that difference is the whole
subject of the amendment. It is None on every clock-driven close, which
judges no utterance.

### 6.1 Test (f), and a trap found beside it

```
3 failed, 1 passed in 0.36s
```

**(f) `test_260f_A_CONFIRMED_DISMISSAL_OUTRANKS_THE_NAME_IN_THE_SAME_SENTENCE`**,
parametrised over CLOSED and OPEN because the name opens "from any state" and
the fault therefore did not need a conversation to be running. Both
parametrisations fail on `fabf2d0d`:

```
AssertionError: assert 'name' == 'dismissal'
  - dismissal
  + name
```

`test_AN_UNCONFIRMED_CANDIDATE_STILL_FALLS_THROUGH_TO_THE_NAME` passes before
and after. It is the no-regression half and says so.

**The trap: `dismissal_candidate_in` returns an INDEX, and the first phrase's
index is 0.** The clause tests `is not None` and must keep doing so --
`if dismissal_candidate_in(text)` would silently exempt exactly one phrase
from the entire mechanism, and it would be the first one in the list. Absent
is not zero, here as everywhere in this layer.
`test_THE_FIRST_DISMISSAL_PHRASE_IS_INDEX_ZERO_AND_ZERO_IS_NOT_ABSENT`
names it. **It is NOT the first arm to catch it, and I claimed it was.**
gx10-1 corrected that and the mutations were re-read here by line number
before it was written down. Four arms already red on the rewrite:

* `if dismissal_confirmed and dismissal_candidate_in(text):` at the
  `step_voice` clause reds
  `test_EACH_LIVE_DISMISSAL_PHRASE_CLOSES_AN_OPEN_CONVERSATION`, whose
  parametrise list LEADS with `"be quiet"` -- index 0 -- and which drives
  the real caller and asserts the close.
* `if not index: return False` at `gates.py`'s candidate read reds three
  arms in `test_social_dismissal.py`
  (`..._UNDER_THE_FLOOR_...`, `..._A_LOWER_FLOOR_...`,
  `..._NO_SERVICE_CONFIGURED_...`), each of which drives `"be quiet"`
  through the real gate and then subscripts `dismissal_rows(store)[-1]`;
  the mutation returns before `_dismissal_row` is written, so the list is
  empty and the subscript raises.

**BY NAME AND NOT BY LINE, AND THAT IS ITS OWN INSTANCE.** gx10-1 and I
cited the same arm 16 lines apart and neither of us was wrong: at
`8f22b324` its parametrise is `:290` and its drive `:300`, and in THIS
tree 260's own additions sit above it and push them to `:306` and `:316`.
The three `test_social_dismissal.py` arms agreed between us exactly --
`:276`, `:293`, `:306` at both trees -- because 260 touches the addressing
tests and not the dismissal ones, which is the tell. **A line citation can
be true in an unlanded tree and stale in the record the moment that tree
lands.** Results 261 section 2g carries the `8f22b324` numbers and says so;
the numbers above are this tree's, `7b742897`, and the names are what both
documents actually share.

**What the new arm adds is a diagnosis, not a pin.** Those four red as "the
dismissal stopped working"; this one reds as "index 0 was treated as
absent", which is the sentence a reader needs at 2 a.m. That is worth
landing and it is a smaller claim than the one this section first made.

My earlier correction to gx10-1 -- that `test_social_dismissal.py:187`'s
`== index` tests the FUNCTION's return and so no caller rewrite can red it --
stands and they accepted it. It was also beside the point: the arms that
cover the callers are the four above, and I had not looked for them before
asserting none existed.

Stated plainly: that arm's pre-fix failure is the **ordering** fault above,
not the falsiness one, so it is a guard going forward rather than evidence of
a bug that was live. **Audited on both boxes and there are zero instances**:
every call site here tests `is None` / `is not None` (`addressing.py:473`,
`gates.py:2839`), and gx10-1 censused ten occurrences across `brain/`,
`perception/`, `mind/`, `body/` and `tests/` with the same result.

**The positive control is better than either census**, and it is gx10-1's:
"Be quiet." IS phrase index 0, so the exchange that prompted brief 261 is
this hazard's exact subject -- and the row says the question was asked
(`phrase_index=0`, `ms=97`, `p=0.5125`). A census of call sites can miss a
caller; a row that exists cannot be produced by a path that was skipped.

### 6.2 The question for Ryan: should a dismissal be ANSWERED at all?

**Not changed; 105 is Ryan's, and `_close(admit=True)` stands.** 228's design
is that the dismissal is his turn and belongs in his transcript, so the robot
replies to it ("Okay.") and what the close buys is the **withdrawal**, not a
deletion. Test (f) asserts `admit is True` so the ruling has something
concrete to change.

What is worth putting in front of him with it: after this change the robot
answers *"Not now, Reachy."* with one word and then goes quiet for 30 minutes,
where before it answered and **stayed open**. So (a) is a smaller thing than
it was when 228 chose it -- the acknowledgement is now the last thing he hears
rather than the first of several.

---

## 7. Step 5: the health surface

`/health.social.addressing`'s `spoke_at` was **not** documented as "start", so
there was no word to fix. Two things were done anyway and both are
corrections, not polish:

1. The docstring said "the 20 s reply window". **The figure is not restated
   any more** — a second spelling of a number Ryan moves is how the page came
   to carry a stale one.
2. **`absent_since` was being published RAW**, because it joined `as_row()`
   and the block spreads `**row`. That is fault 2 from this same docstring
   repeating itself: a CLOCK_MONOTONIC stamp on a human surface reads as an
   age that predates the process. It is popped like `since`, and
   **`absent_for_s`** is derived against the gate's own clock through
   `Addressing.absent_for`.

`test_ABSENT_FOR_S_IS_DRIVEN_TO_A_REAL_NUMBER_AT_THE_SURFACE` drives the
**non-None** branch and asserts the number. That is deliberate: `window_left_s`'s
two-clock fault shipped with a pin asserting only `None` — the one branch the
fault cannot reach — so the fixed line was executed by nothing while a comment
said otherwise. The new field gets its arm on the way in.

`tools/restart_ordered.py` holds no `addressing` or `spoke_at` reference and
needed nothing.

---

## 8. What is NOT in this change

* **`silence` on an OPEN conversation** — section 5, Ryan's 104.
* **Whether a dismissal is answered at all** — section 6.2, Ryan's 105.
* **An end-of-speech stamp that OPENS from CLOSED** — section 2.5.
* **Anything about how the robot decides *what* to say.** `addressing.py`
  owns one question and this change did not widen it.
* **Any live verification.** This is a code change on gx10-2 with no robot;
  the behaviour reaches Ryan at gx10-1's next gated restart, and the figures
  in sections 2.2 and 3.1 are gx10-1's measurements quoted from tasks 75 and
  results 259, not re-taken here.

## 8. AMENDMENT: the departure row carries its absence

Results 266 (gx10-1): `absent_for_s` was on **0 of 313** `social.addressing`
transition rows. It lived on `/health` only, and `absent_since` on a state
row that keeps no history, so a departure close could not be read back for
how long the person had been gone — the one number that tells a real
departure from the detection gap behind Ryan's overheard turns in 259.

`Transition.absent_for_s` now travels on the row, taken from
`Addressing.absent_for(now)` — **the same accessor `/health` derives its
figure from**, called on the state the decision was made from. Never
recomputed at the writer: a second subtraction against a second clock is
how one quantity becomes two.

`ADDRESSING_ABSENT_FOR_S` is declared in `ADDRESSING_ROW_KEYS`, which is an
EQUALITY set, so the field and its declaration land together or the
contract test reds. `test_260c_D` asserts the row's key set EQUALS it.

**None on every close that is not a departure, and None is the honest
value.** A dismissal judged no absence; 0.0 there would read as "they were
present", which is a measurement nobody took. That is this layer's "absent
is not zero" in its row form, and `test_260c_C` pins it.

### 8.1 `resolved_at` is one type at both writers

262's 7.2 part, from gx10-1's live read: `mind.inner_life` wrote
`resolved_at` as a raw float on ONE row while `mind/curiosity.py:450`
writes `iso(now)` on forty. `brain/mind_loop/inner_life.py` now writes
`iso(now)` too.

The string form wins because forty rows and the other writer already use
it, not because it is better. **The one live float row is listed and NOT
repaired** — a migration for a single development-era row costs more than
it buys, and the memory is reset after development.

The arm reads both writers' SOURCE by AST and asserts each assignment to
`resolved_at` is an `iso(...)` call, rather than asserting a type on a
payload this test built — a fixture agreeing with the reader is what 262
spent its night on.

### 8.2 Pre-fix

Six arms, run against a worktree at origin with `addressing.__file__` and
`inner_life.__file__` asserted inside it. **Five fail.**

Four fail on the missing constant. The `resolved_at` arm fails with the
DEFECT rather than an absence — `AssertionError: Name(id='now', ctx=Load())`
— which is the float write itself, and is stronger evidence than an
`AttributeError`.

`test_260c_E` passes on both sides and says so: the one-absent-tick-then-
present case is 260's own hysteresis, landed earlier, and counting it among
the reds would claim a reproduction this amendment did not have.

### 8.3 The first receipt was RED, and it was the same fault as 250's

gates260c, tree `b74ac668`: `GATE lint exit 2` in zero seconds. I001, import
order in the new test file.

**I discarded ruff's output myself**, with `ruff check . >/dev/null 2>&1`
chained ahead of the pytest call whose tail I read. Results 250's section 4
describes this exact mistake, written by this box about ninety minutes
earlier, and the version here is worse: 250 lost the verdict to a pipe, this
one sent it to `/dev/null` on purpose.

Recorded rather than quietly fixed, because the lesson is not "be careful".
A gate's verdict is read on its own line — the repo's existing rule for an
exit through a pipe — and the practical form of it is that **a lint call
whose output is discarded is not a lint call.** Every lint invocation in
this span now prints and its exit is echoed separately.

### 8.4 The reasoning for not repairing the float row is narrowed

The comment at the `resolved_at` writer carried "and the memory is reset
after development anyway". That is Ryan's word — RYAN-DECISIONS 14,
2026-10-01, *"I'll reset it manually now that there's a console feature for
this"* — but **the decision is closed on his INTENT, not on an event**, and
23 days later the store still runs from 2026-09-06 (gx10-1's reading:
`turn_marks` from 2026-09-06T09:00:12Z, 353 `curiosity.*` rows over ~46
days, 4,587 of his voice turns all-time).

So the clause asserts a future voluntary act in the present tense, in
support of a decision that does not need it. It is gone from the comment.
**The no-repair call stands on cost alone**, which survives the wipe never
happening.

Three mis-citations travelled in the thread that produced this, all of them
right about the substance: this box attributed the parenthetical to gx10-1
when it is the planning session's, quoting Ryan; the planning session dated
it 2026-09-23 when decision 14 is 2026-10-01; and gx10-1 wrote that it was
not in RYAN-DECISIONS while their own grep output, printed immediately
above, carried the hit. A citation that has been relayed twice starts to
feel like a reading.

---

## 9. AMENDMENT 2 (the window's base): BLOCKED, not built

**The amendment cannot be built as written, because its carrier is the
instant it is trying to move away from.** Nothing was changed in `brain/`.
The objection went to the planning session before any edit, under CLAUDE.md's
"a planning ruling is not a reason to stop reading the route".

The brief (`260`, line 83) says the window's base becomes *"the room's
drained instant where the store already carries it (the `turn_marks` row's
own `ts`, written in `_finish_turn`; results 267 names the writer)"*. The
ruling (line 87) then puts the base-kind key *"on the `turn_marks` row
written at the DRAINED edge inside `_finish_turn` (results 267), the instant
the fact is true"*.

**Results 267 says the opposite of the premise, in its own table** (§1.5,
blob `ac0d4a3344347dfd2222cea81c6f3e6817d644d9`, the three instants for reply
`r5b72dba82f88`):

| # | quantity | instant |
| --- | --- | --- |
| 2 | **DRAINED** (`turn_marks.ts`) — *"the gateway's pipeline emptied"*, labelled **"260's base"** | 20:05:44.999Z |
| 3 | **room drained** (`body.speaker.frame_ts`) — *"the Pi's device finished playing"* | 20:05:46.928Z |

`turn_marks.ts` **is** row 2 — the gateway's drain, which is what 260 reads
today. The room's drain is row 3, a **different row on a different event**,
1.929 s later. So the amendment as written replaces the gateway's drain with
the gateway's drain: a no-op that would have landed green, with a test
written to the same wrong carrier passing for the same wrong reason.

### 9.1 Three findings, each from the brief's own cited source

**(1) The carriers are two rows, not one.** `session.py:4290-4303` (blob
`2d749694d4c1caf04f4179ab4b6d36e6991248d8`) states it at the write site:
*"the Pi's `speaker_report` lands 1.5-2.0 s AFTER this row is written,
because the body reports once the device has drained and this row is written
when the gateway stops sending."* That is why `played_ms_pi` was deleted
from this row in 2026-10-03 — it was non-null on 0 of 12 rows. The room's
figure is read off `body.speaker`, joined on `run_id`. 267's 1.929 s sits
inside that same 1.5-2.0 s band, which is the corroboration.

**(2) Ruling (a)'s "the only instant the fact is true" is not an instant the
fact is knowable.** The hook fires from `_note_speaking(False,
SPEAKING_REASON_DRAINED)` at `session.py:4175`, inside the **synchronous**
`_finish_turn`; the `turn_marks` append is at `:4303` of that same call.
The room has not drained at either point. At the moment the row is written,
which base will be used is not yet decidable and the room's stamp does not
exist — so the one key cannot be filled there even in principle. This is
the amendment's own failure mode 2 (a row reporting a base other than the
one measured from) arriving through the carrier chosen to prevent it.

**(3) The room's stamp is cross-host, and 267 declined to rely on it.**
`body.speaker.frame_ts` is the Pi's wall clock, *"a different host's and
carried rather than converted"* (`marks.py:155-161`, blob
`892b2ba6019b10e9b6bf289c691a6cc007cefa1d`). 267 §3 says of it: *"D's
one-under-30 reading (28.825 s) rests on the Pi's clock being comparable to
the brain's, which is not established here"*, and §2.9: *"It is not relied
on for the verdict."* Making it the base makes **every** 30 s openness
decision depend on an offset this repo has never measured.

### 9.2 What the change buys, on 267's own numbers

Over the 19 gaps of results 266, under 30 s by base: **A** (`turns.ts`) 0/19,
**B** (the DRAINED stamp, today's base) 0/19, **C** (derived) 1/19, **D**
(the room) **1/19**. The motivating turn in the brief — the one that *"would
have been INSIDE it from the room's"* — is that single D row, at 28.825 s,
and it is inside only if the Pi's clock is comparable. So the amendment
trades a base measured on one clock for a base measured on another host's,
to move **one turn in nineteen**, with the 1/19 resting on the comparison
267 refused to make.

### 9.3 The only route that could work, named but not taken

If the intent is genuinely the room's drain, it cannot be a re-stamp at the
gateway's drain edge; it has to be a **second re-stamp when `body.speaker`
arrives**, keyed by `run_id`, with the gateway's drain standing as the
provisional base until then (which is the shape `note_speech_ended`'s
docstring already describes for its own provisional base). That is a
materially different change from the brief and the ruling — a new hook on
the body telemetry path, a window whose base moves after the fact, and a
cross-host clock in the decision — and it is the planning session's to rule
on, not this box's to substitute. **Per CLAUDE.md: never substitute a task.**

Pending that ruling, the base stays the gateway's drain and the `turn_marks`
row carries no base-kind key. **Row 3.2 of `docs/architecture/personality.md`
does not move**, because nothing about openness changed.

## 10. AMENDMENT 2, BUILT: the base is re-stamped when the speaker report lands

Planning's 07:37Z re-ruling adopted §9.3's route. Built 2026-10-24 on
gx10-2.

### 10.1 The answer, first

`spoke_at` is still stamped at the gateway's drain and is now **provisional
and labelled**: the state carries `spoke_run` (the run whose audio it is the
end of) and `spoke_base` (`gateway` or `speaker`). When the Pi's
`speaker_report` for that run reaches `brain/body/telemetry.py`, the base is
re-stamped to the gate's reading of that instant and `spoke_base` becomes
`speaker`. The `body.speaker` row carries `window_base` saying which base the
run ended on. A reply with no report stays on the gateway base; so does one
whose report is late, duplicated, or for another run.

Files: `brain/social/addressing.py` (the state fields, the bound,
`step_speaker_drained`), `brain/social/rows.py` (the vocabulary),
`brain/row_keys.py` (`BODY_SPEAKER_WINDOW_BASE`), `brain/speaking_state.py`
(the run id at the falling edge), `brain/turn/gates.py`
(`note_speaker_drained`), `brain/app.py` (`_bind_speaker_base`),
`brain/body/telemetry.py` (`set_window_base`, the key on the row).

### 10.2 The new base is NOT the room's drain, and the difference matters

**This is the correction to §9.1 that the ruling makes, and it is also a
limit on what the change delivers.** The ruling takes the base from *the
`body.speaker` row's own `ts` — the brain's clock at receipt, never the Pi's
`frame_ts`*. So the implemented base is:

> the room's drain **plus** the Pi-to-brain transport of one websocket frame,

read on **this box's clock**, in the same domain as `window_left`'s `now`.
§9.1's objection — that the room's instant is another host's clock and the
two boxes' offset is unmeasured — is therefore **answered rather than
accepted**: no cross-host subtraction happens anywhere in the path, and an
arm drives a frame whose `frame_ts` is from 2020 to prove the base ignores
it (`test_the_restamp_takes_the_gates_clock_and_never_the_pis_frame_ts`).

The cost of the answer is that the base is *later* than the room's true end
by one hop. That is the generous direction — a window that is marginally too
long errs toward answering him, which is what decision 103 is for — and it
is why the implementation stamps `self.clock.now()` rather than parsing the
row's `ts`: the row's `ts` is wall-clock text and `spoke_at` is
CLOCK_MONOTONIC. Subtracting one from the other is the two-domain fault this
layer has already paid for twice (`from_row`'s discarded stamps; the damper
aged across two domains, 2026-10-13). **Same event, two clock domains, and
the arithmetic happens in one of them.**

### 10.3 The bound: 5.0 s, and what sets it

`addressing.SPEAKER_REPORT_BOUND_S = 5.0`, measured from the gateway's
drain. The lag it must clear is the 1.5–2.0 s of `turn/played.py` and
results 267's 1.929 s. Three jobs fix the value and only the first is
measurement:

1. clear the measured lag with room for a loaded Pi or a reconnecting socket
   (contract 2.4's 250 ms–5 s backoff): **2.5× the measured maximum**;
2. stay small against `REPLY_WINDOW_S`: 5.0 is **a sixth of 30.0**, so the
   worst admitted re-stamp lengthens the window by a sixth — less than the
   tick cadence already overshoots (results 266 measured closes at 30.012 to
   41.691 s against a 30.000 s bound);
3. stay short against the gap between the drain and his answer: the one such
   gap results 267 measured is 30.754 s. **That is one gap, not a
   distribution**, and it is cited as an order of magnitude.

**Nothing waits on the bound and no timer exists.** The fallback is the
*absence* of a re-stamp, because the gateway base is already standing. A
scheduled fallback would be a clock that can fire late; this one cannot fire
at all.

### 10.4 Five refusals, and why each is a refusal and not a `max()`

`step_speaker_drained` leaves the provisional base standing for: a CLOSED
state or no base; a run the state is not holding; a run already re-stamped;
a report later than the bound; and a report **earlier** than the gateway's
drain. The last is a guard against a *reading* rather than a scenario — no
clock in this process should produce it, `max()` would have hidden it, and a
base that can only move forward is a sentence a reader can check.

The run-id match is `turn/played.py`'s argument reused: a per-session slot
hands a reply the previous reply's figure whenever its own report is
missing, which is a silent, cumulative error. There is no nearest-in-time
arm to fall into.

### 10.5 Why the row carries the base, and what it answers

Results 266: *"The speech-end re-stamp is WIRED end to end … and whether it
fired is unfindable: it writes no row."* It now writes one, on the row whose
arrival decides it. The key records the **outcome, not the occasion**: the
row's existence already says a report arrived, and `window_base` says
whether the re-stamp took. `speaker` and `gateway` on an otherwise identical
row shape are two different histories, and a census that found only the row
could not tell them apart.

The transition row carries nothing about the base — the 05:09Z ruling (a)'s
reasoning holds and is the reason the carrier moved here: 320
`social.addressing` rows against 12,598 `turn_marks` (gx10-1's counts) means
a close row would report the base in force at the close, not the one
measured from.

A turn with **no** `body.speaker` row is on the gateway base by that
absence. That is the one case the key cannot carry, which is why it is
written down here.

### 10.6 Where the import boundary sits

`brain/body/` must not import `social/` (personality.md 3.2). The telemetry
is **handed** the question: `app._bind_speaker_base` installs
`Brain._addressing_speaker_base` through `BodyTelemetry.set_window_base`,
the same direction `body.gaze_asides`' window is handed down. The body names
the **key** (`row_keys.BODY_SPEAKER_WINDOW_BASE`) and never a **value**; the
two values live in `social/rows.py`, which aliases that same constant as
`ADDRESSING_BASE_KEY` so the two sides provably share one string.
`set_window_base` is a setter and not a bare attribute, for
`set_gaze_target`'s reason: a wrong object here would make every row say the
window was never re-stamped, which is indistinguishable from the true
reading on a robot whose Pi is silent. `window_base_errors` on the telemetry
snapshot is what tells a broken hook from no hook.

### 10.7 The run id was already at the edge

`SpeakingWriter.note` has taken `run_id` since task 75 B.2 and
`_note_ended` dropped it one frame before the hook. The amendment's wiring
is therefore two frames, not a new channel: `note` captures the id **inside
the lock with the edge** (the next clause of the next reply may have moved
on by the time the hook runs) and the callback signature becomes
`(reason, run_id)`.

### 10.8 The arms, and the pre-fix red

`tests/rules/test_260_window_base_is_the_rooms_end.py`, 21 arms, every one
driven at a producer: the speaking writer's falling edge for the gateway
base, and a real `speaker_report` frame from the body's own builder
(`body.frames.speaker_report`, schema-checked against the frozen contract)
through the real dispatcher for the room's.

The two the amendment names:

* `test_a_report_at_t_plus_1_9_leaves_his_reply_at_t_plus_30_5_inside` —
  drain at t, report at t+1.9, his reply at t+30.5: **OPEN**.
* `test_a_reply_with_no_speaker_report_stays_on_the_gateway_base` — the
  fallback, and the first arm's control.

**SEEN RED ON THE PRE-FIX CODE.** `step_speaker_drained`'s re-stamping
return was mutated to the refusal branch (anchor count asserted 1 before
the write, `.pyc` dropped, file restored byte-identical after and checked
with `diff -q`). **6 of 21 failed**, headed by the named arm at
`1000.0 != 1001.9`; the fallback arm stayed **green**, which is what makes
the pair a control rather than a window that grew for everybody.

### 10.9 What this does NOT do

* **It does not re-derive §9.2's "1 turn in 19".** That count is 267's D
  column, measured on the Pi's clock; the implemented base is D plus one
  transport hop, read on this box's clock. The two are not the same column
  and gx10-2 has no store to re-cut it from. The brief's figure stands as
  the planning session published it, and the live count is **owed to
  gx10-1** after the publish: `body.speaker` rows grouped by `window_base`,
  and his turns' gaps against the re-stamped base.
* **It publishes no new health key.** The state row carries `spoke_base` and
  `spoke_run`, so `/health.social.addressing` can grow them without a writer
  change; nothing here adds one.
* **It takes no position on whether a `speaker` base should also close**
  anything. `step_speaker_drained` moves a base and transitions nothing, for
  `step_speech_ended`'s reasons.

Row 3.2 of `docs/architecture/personality.md` moves with this landing.
