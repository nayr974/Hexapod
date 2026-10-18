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

**MEASURED 2026-10-17 21:10Z (gx10-1, live tree 7a36eacf, store `mode=ro`, re-derived by the
session itself): SIX ended passes in four hours, not three, every one with ZERO
human turns in the 600 s before it and the microphone muted throughout (muted
08:32:14Z to 19:51:24Z, again from 19:54:20Z); `effects {}` on 6 of 6; all-time
`conversation_ended` passes 145, 7 since 214 went live at the 07:22:21Z restart.**
Passes 1 and 2 follow the two utterances as the mechanism predicts (18:57:32Z to
18:58:42Z; 19:20:49Z to 19:23:06Z, the reply having played 76.9 s and `speaking`
being a clause). **Pass 3 at 19:39:14Z PRECEDES the 19:39:39Z greeting by 50 s and
was not caused by it**: the only `role='user'` row before it is pass 2's OWN WAKE
TURN in session `reachy-iv` (`source IS NULL`, 106 chars, written 3 ms after pass
2), so the inner life armed itself, and passes 4, 5 and 6 (20:15:17Z, 20:17:31Z,
20:23:46Z) are that chain running three deep in 8 min 29 s. So `scene.py:735` is
missing TWO filters, not one: the source AND the session. The live scene row at
21:01:28Z read `since_last_turn_end_s=637.049`, which lands on turn 9695,
`source='social'`, the robot's own: the clock is measuring the robot right now.
214's block was handed to all six, two turns each, 0 of 12 his, byte-identical
across passes 2 and 3 and across 4, 5 and 6; `attribute_turn` rendered them as
the robot's, so the model was told three times in nine minutes that a conversation
it had held with itself had just ended. Not measured, because nothing persists
them: which clause produced the FALSE half of each edge, and the arm-to-pass
delay; pass 3's attribution to pass 2 is inference from the only candidate row,
with the 19:26:42Z brain restart between passes 2 and 3 not separable from it.
The cursor also holds an `armed.scene_change` entry not in `TRIGGERS` that can
never be spent, and `seen.ended_ts` two days stale. gx10-1 writes this reading
as results 220's first section with its queries; the rest of the file is gx10-2's.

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
   `turns` row with `role` `TURN_ROLE_HIS`, `source IN HIS_TURN_SOURCES` AND
   `session_id` equal to the session the scene is about (`reachy`; the inner
   life's wake turns live in `reachy-iv` with `source IS NULL` and fed the
   faculty its own edge three times tonight, so the source filter alone is not
   the fix), the role and sources imported from `row_keys` (never a third spelling of the pair; the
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
   robot row after it asserts no second arming. And two brakes gx10-1's reading asks for,
   both built: (a) THE ARMING WRITES A ROW. `arm`'s false-to-true edge leaves a
   ledger row carrying the four clause values of the scene's `conversation`
   at that tick (`runs_in_flight`, `speaking`, `onset_busy`,
   `since_last_turn_end_s`; numbers and booleans, no text), so the next such
   question is one query and not a reconstruction from stamps; the `inner_life.run`
   tick itself stays rowless. (b) A CONVERSATION WITH NONE OF HIS TURNS IS NOT
   ONE: when the 214 block's turns include zero of his (`HIS_TURN_SOURCES`), the
   ended pass is declined with a counted reason and the arming is spent, the way
   `conversation_lines` already declines a stale span; a test drives a block of
   two robot rows to the refusal and a block with one voice turn to the pass.
   Record, not build: whether the robot's own autonomous rows belong in the
   block as lines at all (`deliver.py:691`'s `ROBOT_GROUNDING`), as a line for
   the planning session.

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
with their reverse-apply reds, step 2's recording, gx10-1's live read as the
file's first section (six passes, written by gx10-1 with its queries), the two publish reads named, and the 2.3
and 4.1 audit rows moved in the same push as the code (the planning session
writes 2.3's prose line at the landing). One receipt (LIGHT unless the span
says FULL), announced to gx10-1 with its tree and due time. Report once at
done. Order on gx10-2: 220 ahead of 209's remainder unless a receipt for 209 is
already running, then 209, 207, 199, results 205's open section.

LANDED 2026-10-17 22:08Z (gx10-2): c134fef3 (code, tests, bench, results 220 from section 2, the
2.3 and 4.1 audit rows in the same push) and c9a03e19 (results sections 5 and 11);
gates220 LIGHT green (9,253 passed plus 14 skipped, tree aea45dcf, no engine stop).
Steps 1 to 3 as written: the scene's last turn by role, `HIS_TURN_SOURCES` and
`rows.SCENE_SESSION` in one `IN`-shaped read; `decide.first_utterance_in_window`
the same; `residents.py:175`'s seed left as a watermark, driven; the arming row
`mind.inner_life.armed` with the four clause values; a pass declined when the span
holds none of his turns. ONE FAULT THE BRIEF DID NOT NAME, found by reading the
clause the fix had not touched: `conversation_ended`'s FIRST clause counted runs in
flight over EVERY session (`console/api._runs_in_flight`) under a docstring saying
'on `reachy`', so an inner-life pass drove `ended` false while it ran and true when
it finished, a complete edge step 1 alone would have left; gx10-1 measured pass 4
as an instance (its run 49.6 s, 24.5 s past the quiet bound). TWO PREMISES
CORRECTED: the amendment's 'the source filter alone leaves the self-feed' was
FALSE (`source IN ('voice','web')` is NULL for a NULL source and already refuses
the wake turn), found by a reverse-apply arm coming back green against a test
written to claim the opposite; the session filter stays as defence, recorded as
untested by production. Step 4's three reads (A, B, C in results 220's publish
section) are gx10-1's at the next restart. Owed to the planning session: the
restless ramp (`mind/drives.py:456`) anchored on the newest turn of ANY role and
source; the 214 span and the scene's `ended` now bounded differently on purpose,
unruled; `tools/reverse_apply.py` (199), the fifth hand copy.

LIVE 2026-10-17 22:59Z (gx10-1): brain restarted 22:14:34Z under the quiet gate (OPEN, his quiet
2,551 s printed), span d7f804d2..f27ddfb8, 22 paths, 7 under brain/src, 220's code
and not 219's; the ORDERED restart worked: the store socket answered 13.5 s after
the brain (a connect test, not the file's existence), perception restarted only then
and its startup line reads `ledger -> store socket`, 1,024 perception rows in the
first ten seconds. THE THREE READS ARE UNEXERCISED, NOT PASSED: the robot has been
alone since the 21:53:39Z `person.leave` (no `person.enter` since, against 4,801
and 1,723 all time), his last turn 21:31:12Z, the mic muted since 21:05:35Z, the last
`l4 words` row 21:37:24Z under the OLD code, so the silence predates the landing;
the faculty is alive (68 gaze rows, 4 `agenda_collect`, 8 `l4 interpret` since).
gx10-1 did not unmute the microphone to produce read B. A watcher with a 3-hour
ceiling captures A, B and C as each becomes available and reports its exits with
the four denominators. Read A's denominator: of 23 autonomous utterances today, 9
were followed by an ended pass within 300 s.

READS 2026-10-18 00:07Z (gx10-1): B PASSES on every named value, the first `mind.inner_life.armed`
row ever written (23:51:38.854Z, `since_last_turn_end_s` 49.843 inside the 25-85
band, the three booleans as specified, exactly 1 arming all time for a conversation
of four of his turns, and `since_his_turn_s` 51.702 landing on his turn 9719, the
quiet clock measuring HIS turn); C PASSES, the first live sight of the runs-in-flight
fix (`ended=1, runs_in_flight=0` at 23:52:03Z while a `reachy-iv` run was
STREAMING); A is VOID by its own control (three of his turns inside the window; the
one pass and one arming there belong to a real conversation, which is the fix
redirecting the faculty and not suppressing it) and is re-armed for a window with no
human turn. gx10-1's watcher first reported B as 0: its window end was built with
`date -d "+95 seconds"`, whole seconds, bound 23:51:38 against an arming at
23:51:38.854, missed by 104 ms; re-armed keeping milliseconds with the bound test
printed. Turn 9722 (4,436 chars) was in `reachy-iv` and not spoken.

READ A 2026-10-18 22:17Z (gx10-1): ran on the 21:30:15Z presence turn, 0 of his turns in the
window (a real reading), printed FAILS, and the verdict is WRONG on all three clauses,
so it is recorded INCONCLUSIVE and 220's clock is confirmed by a second independent
reading. The scene clause read `$.ended` at the top level (NULL) where the field is
`$.conversation.ended` (TRUE): the clause passes. The two armings in the window
(21:30:32Z, 21:31:32Z) carry `since_his_turn_s` 66,442 s, eighteen and a half hours,
his last voice turn before tonight: the trigger armed on HIS long quiet, which is the
fix working; an arming from the robot's own utterance would have carried 25 to 85 s.
So read A as specified cannot tell 'the autonomous utterance armed it' from 'his long
quiet armed it inside the window' and must read FAILS whenever he has been away for
hours; its clause gains the row's own discriminator (an arming counts against the
utterance only if `since_last_turn_end_s` is consistent with it), the scene path is
the nested one, values printed rather than booleans. gx10-1 rewrites the watcher and
drives the control first.
