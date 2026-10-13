# Task 164: the robot takes its head off his face during replies; the `facing: false` fix has no caller (gx10-2)

Box: gx10-2. AHEAD of 163 on its queue (a live fault on every reply with an
initiated act since 2026-10-12 outranks a labelling defect). Results:
`docs/results/164-facing-false-has-no-caller.md`. Found by gx10-2 inside
brief 152 (results 152 sections 1.2 and 8), ruled here 2026-10-13 19:1xZ.
Author: the planning session.

## The standing fault, in full

Since 2026-10-12, on every reply during which the social layer initiates an
act, the robot's head leaves Ryan's face: the emotion frame goes out with the
facing channels at full authority (CORRECTED 2026-10-13 21:1xZ on gx10-1's
read: the 48.70 deg this brief first quoted is `emotion_specs.py:257`'s
`amplitude=0.85` rad, a spec literal recovered through the chain, not a
measurement of the head; the measured member of that family is the worst
facing error, 55.04 deg, measured in `body/src/body/__init__.py:32-38`, the body
0.8.10 header: 47 Hz integrator, head seeded on the face, worst |head - face|
over 6 s, 11 specs x 3 bearings; results 146 holds the CONSTANT at :202,
not this measurement). Task 156(b) (10c77a2d) added
`facing=not in_conversation` on a composed act's emotion frame
(`bid.py:298-303` for `answer`, `:377` for `initiate`) so the body withholds
the two channels that aim the head while he is in conversation. It is never
sent with `facing: false` from production:

- `MomentTask.tick` is the only production site that computes
  `in_conversation` (`moment.py:1790-1791`, from the conversation row's
  state against `rows.CONVERSATION_ACTIVE_STATES`) and hands it to
  `_answer_new_openings` -> `Answerer.answer` ALONE. `answer` gets no
  `episode_s`, and `rung_for` (`bid.py:105-121`) needs `episode_s >=
  rows.EPISODE_RUNG1_S` for any emotion-bearing rung, so the answer path
  reaches only the glance rung; and in a conversation the same tick's hold
  has already set `Follow(id:Ryan)`, so that arm declines (measured through
  the real tick: acts 0, no act row). The one wired consumer can never
  animate.
- The two sites that CAN animate pass no `in_conversation` and take the
  permissive default (`False`, so `facing=True`): `perform.py:98`
  (`answerer.initiate(rung=..., who=..., why=..., valence=..., beeps=...,
  speaking=...)`, the decision performer) and `l4.py:558`
  (`answerer.initiate(rung=..., who=..., why=why or "l4_instead",
  valence=...)`, the INSTEAD route).

Both wirings change head behaviour, so Ryan's next window CONFIRMS the
change; nothing here waits on him.

## Steps

1. **Thread `in_conversation` to both animating sites from the one place
   it is computed.** The tick already has it at `moment.py:1790`; it reaches
   `perform`'s decision performer and `l4`'s INSTEAD route by the same
   argument shape `_answer_new_openings` takes (a keyword, default `False`
   only where a test builds the piece alone; the production callers pass
   it explicitly, and a test walks `brain/src` for every `.initiate(` call
   and asserts each production caller passes `in_conversation`). If the
   decision performer is called from somewhere that does not have the
   conversation row, the row is read there through `turn/gates.read_room`'s
   sibling, never a second spelling of the state set.
2. **Pin the wiring, not the field.** 152's pin reds the day it is wired;
   replace it with the positive: a test drives the real tick with a
   conversation ACTIVE and a decision at an emotion-bearing rung, and
   asserts the emotion frame sent carries `facing: false`; a second drives
   the conversation idle and asserts `facing: true`. Red on the pre-fix
   tree by reverse-applying step 1.
3. **The glance-only answer path is recorded, not changed.** `answer`
   without `episode_s` reaching only the glance rung, and the Follow hold
   declining it in conversation, is a finding for the design (3.1's answer
   openings); write it in the results with the measured `acts 0`, propose
   nothing.
4. **Measure after the publish, in two arms that never share a column**
   (RULED 2026-10-13 21:3xZ on gx10-1's reading: 55.04 is the WORST of an
   offline sweep from a controlled start, and a live peak during his replies
   starts where the last tick left the head, at whatever bearing his face is,
   one spec per reply, at an unknown phase; same unit, same name, not the same
   quantity).
   - **The in-room read, gx10-1's publishing step line:** first sentence, the
     DISCRIMINATION: weight 0.0 on both facing channels while a reply is
     active and restored when it is not, read off the live bus with the
     emotion known to have fired inside the window, a yes/no on whether the
     fix has a caller. Beside it a live `|head - face|` as TELEMETRY with its
     population named (replies counted, the spec on each, the bearing at each
     instant, the bound), compared to nothing.
   - **The magnitude, an offline bench arm on either box, no human needed:**
     re-run the header's own sweep after the fix by its own method
     (`body/src/body/__init__.py:32-38`: 47 Hz integrator, head seeded on the
     face, worst |head - face| over 6 s, 11 specs x 3 bearings) with a reply
     ACTIVE, and compare row for row against the 11 x 3 table there (worst
     55.04 `curious` at 60/15). Under `facing: false` every row should read
     near zero; the same sweep with no reply active reproduces the table.
     gx10-2 runs it inside this brief; it does not wait on Ryan.
5. **Clean-up found alongside, in the same commit if one-line, else
   named:** `glance_aside_period_s` has no production caller (design 3.1's
   periodic look-aside unimplemented; two test callers), so its constant
   is marked unreached by a test that asserts the production caller set is
   EMPTY and names the design section, as 139.1 pinned the unreachable
   rungs.

## Acceptance

- Both production `initiate` callers pass `in_conversation`; the walk test
  asserts it; the active/idle pair drives `facing` both ways, red pre-fix.
- One four-gate receipt (announced to gx10-1 directly); the publishing
  restart gx10-1's with the after-read named in its step line.
- Results 164 with the before figure's query, the acts-0 finding, and the
  unreached-constant pin.
- Report once at done.
