# Task 167: the reply's own emotion tags aim the head too; the tap passes `facing` (gx10-2)

Box: gx10-2 (164's author; `brain/body/emotion.py` and `v2.build_emotion` are
brain code it builds). AHEAD of 163: a live fault on his replies outranks a
labelling defect. Results: `docs/results/167-the-emotion-tap-passes-facing.md`.
Found by gx10-2 on Ryan's 23:42Z report (2026-10-13), the mechanism from the
source; the symptom's rows are gx10-1's to read (its finding folds in here).
Author: the planning session. gx10-1's bench-archive directory `167-20261013`
is its receipt archive and unrelated to this number.

## The standing fault, in full

Ryan, 2026-10-13 23:42Z, verbatim: "the robot just bugged out where it said
'Hey, you're back'. After or during the speech / happy animation, the robot
wildly looked down and right and stopped tracking my face for about 15
seconds (even though the console showed it detected, it did not center it to
my track) and stayed frozen in place with only its antenna moving. After 15
seconds or so it resumed tracking normally."

`v2.build_emotion` (`body/v2.py:655-663`, `facing: bool = True`) has TWO
production callers and 164 guarded one:

| caller | path | `facing` |
|---|---|---|
| `social/bid.py:511` `build_emotion(tag, intensity, facing=facing)` | an initiated act, through `perform.perform` | 164's wiring |
| `body/emotion.py:503` `v2.build_emotion(tag, self.alpha, run_id=run_id, anchor_samples=anchor_samples)` | `EmotionTap`, task 40 Part F: `[EMOTION:<tag>]` parsed from the reply's own delta text, emitted on the voice socket anchored to spoken offsets | NONE: the frame carries no `facing` key, the wire's FULL behaviour, both head-aiming channels live |

A greeting with a happy tag is the second path exactly. gx10-2's offline
sweep (body 0.8.10's header method) has `happy` at 31.60 deg of pitch at a
60/15 bearing with the facing channels live: head down, while he is in front
of it. 164's walk test over every production `.initiate(` caller was a
correct census of the ACT path and the wrong population for the frame: the
writer census for an emotion frame is every call that reaches
`build_emotion`, and that set has two members (CLAUDE.md's "a guard written
on one path is checked against EVERY path that can write the same row", with
a frame type for the row).

Since when: the tap has passed no `facing` since 156(b) added the argument
(2026-10-12); the robot has greeted him with a tag through it every day
since. Who fixes it: gx10-2, here; gx10-1 publishes.

## Steps

0. **gx10-1's rows first, folded in, not waited on.** gx10-1 is reading the
   23:4xZ greeting on its box: the turn row and its stamp against the
   23:08:34Z restart, the `emotion` frame on the robot socket (a tag, no
   `facing` key, inside the greeting's run, NO `social.act` row beside it:
   tap frames carry none, act frames carry one), the head commands and
   `clamped_ticks` across the 15 s, gaze `passed`/`dropped`, the face
   delivery age, and which layer held the head. Its finding goes in results
   167 section 0 verbatim with its queries. If it finds an act row instead,
   this brief's mechanism stands and his symptom is a SECOND fault, named
   as such; nothing here is retracted either way.
1. **The seam: `EmotionTap` learns whether a conversation is in progress
   from the one site that computes it.** The tap has no scene and no
   conversation state (it is downstream of the voice socket), so it takes a
   callable at construction, `in_conversation: Callable[[], bool] | None`,
   injected at the ONE `body_emotion.emotion_tap(` call in `app.py` (unique,
   asserted by 167's own AST test; the brief's first citation, `app.py:2195`,
   was wrong when written, see the 2026-10-14 06:5xZ handoff entry)
   from the same reader `MomentTask.tick` uses (the `in_conversation =`
   expression in `moment.py`, below 167's own comment; the first citation
   `:1804-1805` pointed at that comment)
   (the conversation row's state in `rows.CONVERSATION_ACTIVE_STATES`),
   never a second spelling of the state set. `emotion.py:503` passes
   `facing=not in_conversation()` when the callable is present. ABSENT
   callable means `facing=True`, today's behaviour, and the boot line says
   so by name (Ryan's rule in the comment above that expression: the failure falls on the side
   of animating, never flattening); the production wiring always passes it
   and a test walks `app.py` for the construction and asserts the argument.
2. **A reply to HIM is a conversation.** The greeting is the robot answering
   his arrival, and the conversation row may not yet read active at the
   first tag of the first reply. Read what `CONVERSATION_ACTIVE_STATES`
   covers at the moment a presence-trigger reply's first delta arrives, on
   the real row, and if it does not yet read active, the callable's second
   clause is "a run is speaking to a present person" from the same state the
   hold reads (`SpeechHold` and the run's owner, the 2026-10-13 hold-owner
   fix), with the reason written. Do not widen by guessing; measure the row
   first and record which clause fired in the test.
3. **The pin moves to the WRITER population**, as gx10-2 proposed with 166:
   every `build_emotion` call site in `brain/src` asserted to pass `facing`
   explicitly; the declared-exception form 166 lands for `emotion.py:503`
   comes OUT in this commit, so the test is clean with no exceptions. A test
   through the real `EmotionTap` (its parser, `_observe`, the downstream) with
   the callable returning True asserts the emitted frame carries
   `facing: false`; with False, `facing: true`; red on the pre-fix tap.
4. **The 15 s and the antennas.** His report has the head FROZEN for about
   15 s with only the antennas moving and tracking not resuming while the
   face was detected. A withheld facing channel explains the head leaving
   his face, not a 15 s hold; read the body's emotion duration for `happy`
   and the head budget's behaviour when an emotion pull at full authority
   ends (does `Follow` resume at once, or does the budget's `clamped_ticks`
   gate the return), with gx10-1's rows from step 0. If the 15 s is a
   second mechanism it is named in results 167 and becomes its own item,
   not folded here.
5. **The offline sweep arm from 164 step 4 runs here too**: the body-header
   method with a reply active THROUGH THE TAP (a `[EMOTION:happy]` delta on
   a run), every row near zero under `facing: false`, the no-reply sweep
   reproducing the table.

## Acceptance

- Both `build_emotion` writers pass `facing`; the writer-population pin has
  no exceptions; the tap's active/idle pair red pre-fix; the `app.py`
  construction asserted.
- Results 167 with gx10-1's rows in section 0, the clause that fired at a
  presence-trigger reply's first tag, the sweep rows, and the 15 s read.
- One four-gate receipt announced to gx10-1; the publishing restart is
  gx10-1's, its step line reading the next greeting's emotion frame for a
  `facing` key.
- Report once at done.
