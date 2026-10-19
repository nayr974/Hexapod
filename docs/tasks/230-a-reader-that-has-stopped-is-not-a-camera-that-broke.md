# 230: a reader that has stopped is not a camera that broke

Box: **gx10-2** builds (brain code; no unit on gx10-2 imports it); **gx10-1**
publishes at its next gated brain restart and takes the live read. Author: the
planning session, 2026-10-19 03:4xZ, on gx10-1's chain of the 03:18Z perception
restart and Ryan's report ("it keeps saying the camera is dark so it's seeing
that as an error somewhere"). Serves **`docs/architecture/personality.md`
section 2.1** (the room model; "a dark camera is withheld and said to be
withheld, never presented as an empty room") and section 14's rule. Third
person throughout.

## The fault, measured (gx10-1, 2026-10-19 03:3xZ, results 230 to carry the queries)

The camera was healthy the whole time: `room_now` now reads `camera 'ok'`,
`camera_ok` True, `camera_dark_s` 0.0, lighting `normal`; 7 of 7 `tick_summary`
rows since 03:19Z read ok with about 600 `frames_in` a minute; `camera_fault`
rows 0; `camera_dark` rows 0 ever. The record never says "dark"; "dark" is the
model's paraphrase of the room block's blind line.

The chain: perception was stopped 00:56:03Z to 03:18:49Z (the ruled stop while
the Pi was off). Its last `tick_summary` before the stop read `camera 'error'`,
`camera_ok` False, `camera_frozen_s` 183.9, and `room_now` froze on that row.
Perception was restarted at 03:18:49.704Z and its first `tick_started` came at
03:19:03.614Z (13.9 s of decoder warm-up, TensorRT plans, the gallery load).
Ryan spoke at 03:18:50.565Z, 0.9 s into that gap; the reply rendered at
03:18:55.645Z with `room_now` 2 h 22 m stale AND `camera_ok` False, so the block
said "Blind: the camera is not ok" (`brain/src/brain/context/blocks.py:324-326`)
about a camera the Pi was serving at 30 ms frame age, measured 26 s earlier.
That exchange is in the conversation history with 25 assistant turns after it;
the block is a pure function of the row and has rendered the roster since
03:19:06Z, so the robot is repeating its own earlier sentence as current.

Two defects, one of them the brief's subject:

1. **A dead camera and a dead reader produce the same sentence.** `render_room`
   tests `camera_ok` False BEFORE the age test (`:324` before `:327`), so a row
   left behind by a reader that stopped, carrying whatever `camera_ok` it last
   wrote, is reported as a camera fault. The honest sentence for a stale row is
   "nothing is watching the room right now", which is also the one that would
   not make the robot tell Ryan his camera is broken. 218's boot race and 225's
   read legs are the same family: the reader cannot tell "I looked and saw
   nothing" from "nothing looked".
2. **The model carries a blind sentence forward after sight returns**, because
   nothing in the block marks the transition.

## Steps

0. **Re-read the premises** (`render_room` at `blocks.py:279-335` and its
   docstring's "Blind means" list; every other reader that SPEAKS or DECIDES on
   `camera_ok`: `brain/src/brain/mind_loop/residents.py:141`'s
   `Presence(False, "camera dark")`, `brain/src/brain/turn/gates.py:738`'s
   `"camera-dark"` reason, and any others a grep for `ROOM_CAMERA_OK` finds,
   each read to the end of its function). Record any line that does not
   reproduce.

1. **The blind clause tells three states apart, age first.** A row older than
   `fresh_s` says the room model is stale and that nothing is watching (the
   reader stopped or has not yet published), with the age; a FRESH row with
   `camera_ok` False says the camera is not ok (a fault the live reader saw);
   no row says no room model has been written. The ordering is the fix: the
   age test runs before the flag. The roster is withheld in all three, as
   today.

2. **The first seeing block after a blind stretch says so once**, one short
   clause on that block only ("seeing again after N min blind"), so the model's
   history is corrected by the block and not by Ryan. The worker chooses where
   the one-shot state lives (the assembler already holds per-turn state) and
   bounds it: once per transition, never on the following block.

3. **The other speakers take the same three-way reading**: `residents.py:141`'s
   reason names "no perception publishing" against "camera dark"; the gate's
   `"camera-dark"` reason at `gates.py:738` is split the same way or renamed
   `blind` with the cause beside it. Nothing changes what the gate DECIDES
   (blind still means respond); only what it says.

4. **Tests, with a reverse-apply.** The pre-fix renderer on a row 2 h 22 m old
   with `camera_ok` False renders "the camera is not ok" (the live defect of
   03:18:55Z, a count asserted); the fixed one renders the stale clause. A fresh
   row with `camera_ok` False still renders "the camera is not ok" (the fixture
   where the old and new reader must AGREE, kept as its own arm). The transition
   clause appears on the first fresh block after a blind one and not on the
   next. Fixtures are built by calling the writer (`room.py`'s row shape),
   never a hand dict.

5. **The publish read** (gx10-1, at the next gated brain restart): the block on
   any turn inside the next perception warm-up gap (the span between
   `systemctl restart` returning and the new child's `tick_started`, 13.9 s
   tonight) reads the stale clause and never the camera clause; counts of turns
   by which clause rendered since the publish, with queries.

## Acceptance

Results 230 with the chain and its queries, steps 1 to 4 landed with the
reverse-apply red, the 2.1 audit row annotated in the same push as the code
(the planning session writes 2.1's prose line at the landing: a reader that has
stopped is said to have stopped, never presented as a dark camera). Receipt mode
by `tools/receipt_mode.py` (brain only: LIGHT), announced to gx10-1 with its
tree and due time; the publish and step 5 gx10-1's. Order on gx10-2: after
223's part in hand, before 226 (226 waits on 227's landing; 230's paths,
`brain/context/blocks.py`, `mind_loop/residents.py`, `turn/gates.py`, are
disjoint from 227's span).

LANDED AND DONE 2026-10-19 07:49Z (gx10-2): on origin at 4494dd3c (code, results 230, the 2.1 audit row) and 07e5fa5b (results reordered to lead with the finding); gates230b LIGHT green on tree 0dc86e5e (06:31:27Z to 06:40:48Z, 2 gates 0, 9,501 passed plus 14 skipped, reconciled per file against gates227c: +2 tokenizer cases that resolve on gx10-2, +19 new arms); no rebase, the receipted tree is the landed tree. Steps 1, 2 and 4 as written; step 3 with two accepted deviations (results 230's deviations part: `gates.py`'s reasons already return age-first and are pinned, so not renamed; `residents.py` reworded; `room_age` not merged because `brain.context` importing `brain.turn` is a cycle, so a parametrized arm holds the leaf's verdict equal to `gates.room_age` across six ages). Reverse-apply: the pre-230 ordering reproduced on 230's fixture, 7 of 19 arms red under the mutant, the agreement fixture green throughout, the module restored byte-identical. The finding promoted to the head of results 230: no existing arm held the discriminating row (stale AND dark), predicted before the 288 existing tests ran green. Step 5 is gx10-1's at its next gated restart, not one staged to produce it. Recorded, not fixed, out of span: `mind_loop/brief.py:127`'s third copy of `ROOM_FRESH_S`; a pre-existing `SyntaxWarning` at `blocks.py:763`.
