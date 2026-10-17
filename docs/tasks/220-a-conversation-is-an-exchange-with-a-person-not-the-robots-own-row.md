# 220: a conversation is an exchange with a person, not the robot's own row

Box: **gx10-2** (brain code; no store; the live counts come from gx10-1 and are
quoted with their provenance). Author: the planning session, 2026-10-17 21:0xZ,
on Ryan's report ("the robot got three 'conversation ended' prompts in a row")
and the tree read this hour (origin 0cbe85d7). Serves
**`docs/architecture/personality.md` section 2.3** (the scene knows "whether a
conversation is over"), **section 4.1** (the inner life's ended-trigger pass is
one reflection on a conversation that happened), and section 14's rule. Third
person throughout.

## What happened

Three inner-life passes with the trigger "the conversation ended" in a row this
evening, with nobody having spoken to the robot. Today's three autonomous
utterances were a presence greeting at 18:57:32Z (turns 9656/9657), the loom
remark at 19:20:49Z (9660/9661, brief 219's subject) and a second presence
greeting at 19:39:39Z (9667/9668). gx10-1's read of the `mind.inner_life` rows
against those stamps is owed into results 220's first section (the planning
session asked for it at 20:5xZ); the mechanism below predicts one ended pass
about 25 s after each robot utterance, and the brief is written on the code.

## The mechanism, read in the tree this hour

The scene's `ended` is a conjunction of four (`social/scene.py:173-194`,
`conversation_ended`): no run in flight, not speaking, onset not busy, and
`ENDED_QUIET_S` (25 s, `rows.py:159`) since the last turn ended. The fourth
clause's reading is `_since_last_turn_end` (`scene.py:726-744`), which queries
`turns` for the newest row `where={"role": "user"}` with **no filter on
`source`**. Since migration 0020 the social layer writes its remark as a
`role='user'` row (`source='social'`), and since 163 the presence path and the
proposer write theirs labelled too; so every autonomous prompt the robot gives
ITSELF is, to the scene, a turn that just ended. A conversation of nobody's
begins at the robot's own row, `ended` goes false, and 25 s later goes true,
which is the false-to-true edge the inner life arms on
(`mind_loop/inner_life.py:371-375`, `arm`) and spends a pass on
(`:419-424`, "The conversation just ended. Think about what was said").

The tree already names this fault and its owner. `row_keys.py:2357-2371`:
"`turns.role='user'` is NOT 'Ryan said this' ... two readers have already reset
his quiet timer on the robot talking to itself ... his two channels are these
and are named ONCE": `HIS_TURN_SOURCES = ("voice", "web")`, held equal to the
quiet gate's `RYAN_SOURCES` by `test_his_sources_agree_with_the_quiet_gate`.
The inner life's own readings use it (`inner_life.py:489-491`); the residents'
cursor was corrected to it by 185 step 2 (`residents.py:186-190`'s comment).
`scene.py:735` is a third reader that was never corrected, and it is the one
that defines what a conversation IS for the whole social layer.

## Steps

0. **Re-read the premises** above against the tree before building, and
   enumerate every consumer of `since_last_turn_end_s`, `conversation.ended`
   and `conversation.state` (`scene.py`'s own openings, the moment's
   `in_conversation`, the inner life's trigger, the console's views, the
   decision engine's state, anything else `grep` finds), reading each to the
   end of its function and writing one line per consumer on what changes for
   it when the robot's own rows stop counting. Also list every `turns` query
   on `role='user'` in `brain/` and `mind/` with no source filter
   (`scene.py:735`, `decide.py:573`, `residents.py:175`'s cursor seed, any
   other) and say for each whether it means HIS turn or ANY turn; the ones
   that mean his are in scope.

1. **The scene's last turn is his.** `_since_last_turn_end` reads the newest
   `turns` row with `role` `TURN_ROLE_HIS` and `source IN HIS_TURN_SOURCES`,
   both imported from `row_keys` (never a third spelling of the pair; the
   store's `query` may need an `in` shape or two reads, the worker chooses
   and records). `conversation_ended`'s docstring and `rows.py:157-159`'s
   comment say what a conversation is: an exchange with a person; the robot's
   own utterances neither begin nor end one. Tests build the rows BY CALLING
   THE WRITERS (the engine's user-turn persist for a `remark_turn` and for a
   presence turn, and for a voice turn), never hand dicts, and assert: a
   social row and a presence row do not move `since_last_turn_end_s`; a voice
   row does; `ended` stays true across the robot's own greeting after his
   last turn is older than 25 s. Reverse-apply reproduces the live defect
   (a social row alone makes `ended` false then true) in the test's text.

2. **The inner life's ended trigger follows.** With step 1, `arm`'s edge fires
   only after a conversation that held his turn. One arm drives the whole
   path (scene row written from the fixture's turns, `take_readings`, `arm`,
   `choose_trigger`) with three robot-only rows and asserts nothing is armed;
   a second with one voice row then quiet asserts one arming, and a third
   robot row after it asserts no second arming. Record, not build: whether
   the 214 conversation block handed to an ended pass contains the robot's
   own autonomous rows as lines (`deliver.py:691`'s `ROBOT_GROUNDING`), and
   whether that is wanted, as a line for the planning session.

3. **The other readers found in step 0 that mean his turn** take the same
   import, each with a test that drives a robot-written row through it and
   asserts it is ignored; readers that genuinely mean any turn are left and
   named in the results with the reason.

4. **The publish step line** (gx10-1 takes the restart; this brief's code goes
   live with gx10-1's next gated restart, named as a passenger from the span
   diff): the first autonomous utterance after the restart followed, over the
   next five minutes, by NO `mind.inner_life` row with
   `trigger='conversation_ended'` and by `social.scene.conversation.ended`
   staying true, with the query; and the first voice turn of his followed by
   exactly one such row after 25 s of quiet. gx10-2 names the two reads in
   results 220 for gx10-1 to take.

## Acceptance

Results 220 with step 0's consumer table and query list, steps 1 to 3 landed
with their reverse-apply reds, step 2's recording, the live three-pass read
from gx10-1 quoted with provenance, the two publish reads named, and the 2.3
and 4.1 audit rows moved in the same push as the code (the planning session
writes 2.3's prose line at the landing). One receipt (LIGHT unless the span
says FULL), announced to gx10-1 with its tree and due time. Report once at
done. Order on gx10-2: 220 ahead of 209's remainder unless a receipt for 209 is
already running, then 209, 207, 199, results 205's open section.
