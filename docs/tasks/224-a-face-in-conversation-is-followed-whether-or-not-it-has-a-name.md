# 224: a face in conversation is followed whether or not it has a name

Box: **gx10-2** builds (perception's gaze frame, the brain's reader, the two
frame builders, the contract); **gx10-1** runs the replay arm on its recordings,
deploys the body if the Pi's parser needs the new key, and takes the publish.
Author: the planning session, 2026-10-18 22:0xZ, on Ryan's word (verbatim: "the
robot doesn't seem to track a face it doesn't have recognized. It should still
track and look at a face that it is in an active conversation with, following
the same decaying logic as with a known face"). Serves
**`docs/architecture/personality.md` section 3.1** (the gaze policy: "follow a
person"; "focus on a person decays with interaction, so the robot does not
stare") and **section 2.1** (the room model keys every person `id:`, `anon:` or
`tr:`), and section 14's rule. Third person throughout.

## The fault, read in the tree (origin 3fee7678)

The gaze policy's `Follow(who)` passes a perception frame only when the frame's
person equals the policy's target (`gaze_policy.py:871-873`, `passes =
(policy.who is None or who == policy.who) and not resting`). The frame's person
is `frame_who` (`:444-485`): `id:<label>` when the frame carries a label, else
`track:<wire track id>`, else None. The social layer names its targets in
ROSTER-KEY space, where an unrecognised person is `anon:<pid>` (`people.py:396-
398`'s ladder: `id:<name>` else `anon:<pid>` else `tr:<track_id>`), and the
frame carries neither the pid nor the roster key: `build_target` (`gaze.py:441-
480`) writes `track_id` (the wire integer) and `label` (the identity or null),
per contract 4.10.1 (`body-protocol-v2.md:1008-1026`). So `Follow('anon:…')`
compares `track:7` against `anon:1b7ef7` and drops every frame. `frame_who`'s
own docstring (`:470-474`) says exactly this, calls it "the half that is not
fixed", and `tests/rules/test_social_gaze_policy.py:917`
(`test_an_unnamed_person_still_cannot_be_followed`) pins the limitation so a fix
goes red deliberately. Tonight, after the cold boot left the face gallery not
recognising Ryan, the social layer followed him as `anon:1b7ef7` (27 `follow`
rows on that target, the relay's snapshot reading `follow`), and the head could
not have moved for it; he saw a robot that talked to him and did not look at
him. The focus logic itself is already key-agnostic: `Moment.focus_of(who)`
(`moment.py:933`) and the decay (`:92`) are keyed by whatever roster key the
scene carries, and `render` passed the `anon:` key into `Follow` tonight. Only
the frame cannot say who it is about.

## Premise corrected 2026-10-18 21:57Z (gx10-1's root cause; brief 225)

Tonight's head never followed him for a cause UPSTREAM of this brief: perception's
pose reader was bound to a stub at start (a boot race put it on a log-only sink
with no `.get`), so the gaze stage built ZERO targets all boot (`targets_no_pose
9,890`, `frames_new 0`), nothing reached `frame_who`, and the anon-drop this brief
fixes never ran; the same cause broke recognition (camera-motion compensation never
ran, every key churned `anon:`). A perception-only restart at 21:53Z restored
targets, recognition and following in one step. That is brief 225 (gx10-1). This
brief's subject stands on the tree alone: `Follow('anon:…')` drops every frame by
construction, pinned by the test it flips; the sentence above about tonight is
withdrawn as its evidence. The pose row's `who` stamp (ruling 2) is SOUND: `who`
NULL on 463 rows was a true reading of a head nothing aimed, and 206 of 207 rows
carried a `who` the moment a face reached it (the pre-reboot control, 7,323
`follow` rows with `who` set). TWO ADDED STEPS from the same reading: (6) the relay's
`gaze_target()` (`gaze_relay.py:1845-1852`) returns `self.last_target`, a latch
written only inside `_push` (`:1838`), so under `Follow` or `Glance` with no frames
the pose row keeps reporting the last EXPLORE stamp (age mean 154.5 s, max 336.9 s;
166 of 195 `explore` rows outside the two windows explore was in force); it returns
the live kind and `who` off `self.policy.policy` (the read `_drop_watch` already does
at `:1441-1442`) with the latched instant as the third element, and
`test_pose_row_carries_the_look.py:88-124`, which calls `relay._push` directly and so
never exercises `Follow` in force with no push, gains that arm. (7) `GLANCE_KEY_SPACES
= ("id:", "anon:")` is tested against `frame_who`, which can never return a bare
`anon:` key today, so the glance refuses every unnamed person at `gaze_policy.py:839`;
step 1's `who` on the frame fixes it by construction, and the arm
`test_BOTH_MINTED_SPACES_COUNT_AND_NOTHING_ELSE_DOES`, whose frame carries the
literal `"anon:450ed9"` as its LABEL and so passes through the `id:` prefix, is
rebuilt from `build_target` with a real `anon:` roster key so it would go red with
`("id:",)` alone.

## Steps

0. **Re-read the premises against the tree**: the two frame builders
   (`perception/gaze.py:build_target`, `brain/body/v2.py:build_gaze_target`,
   held to one key set by `tests/rules/test_perception_gaze.py`), `frame_who`,
   `on_frame`'s match, the contract's 4.10.1 text, the pinned test, and how the
   gaze stage reaches the entity it builds a frame for (`gaze.py:1018-1040`:
   `entity.identity`, `entity.track_id`; whether the entity carries the roster
   key or the stage must ask `people.entity_key(track, now)` for it, and with
   which clock). Then the body's side: where the Pi's shell parses a gaze frame
   and whether it refuses an unknown key (strict schema or pass-through), from
   `body/` and the contract's own validation section. Record any line that does
   not reproduce.

1. **The frame carries the roster key.** Contract 4.10.1 gains `who`: the
   roster key perception already spells for this person (`id:<name>`,
   `anon:<pid>`, or `tr:<track_id>` before the mint), or null; `label` and
   `track_id` stay as they are for the body's own tracker. Both builders write
   it from ONE spelling: perception's from `entity_key` (the same function the
   room row uses, never a second ladder), the brain's builder mirrored, and the
   same-key-set test moves with them. The body: if its parser passes unknown
   keys through, nothing changes on the Pi and the results say so with the line
   that proves it; if it refuses them, `body` gains the optional field (a
   version bump in its four places), gx10-1 builds and deploys the wheel by the
   documented route, and the publish line names the version at `/status`.

2. **The reader follows the key.** `frame_who` returns the frame's `who` when
   present (any of the three rungs), falling back to today's `id:<label>` and
   `track:<id>` for a frame from an older perception, so a brain restarted
   before perception is not blind. `Follow` and `Glance` match on it unchanged.
   `tr:` stays excluded from the GLANCE on mint (`GLANCE_KEY_SPACES`, 210's
   rule) and from the arrival wake; whether a `Follow('tr:…')` is ever rendered
   is the moment's business (its roster is the scene's people, `id:` and
   `anon:`), recorded as read, not changed here.

3. **Tests.** The pinned test flips: an unnamed person CAN be followed when the
   frame carries `anon:<pid>`, with its docstring rewritten to say what changed
   and why (the limitation it recorded is closed by the frame, not by letting
   an unmatched frame pass, which it still refuses: a frame for `anon:aaaa`
   under `Follow('anon:bbbb')` is dropped, asserted). The fixture builds the
   frame by CALLING perception's `build_target` with an `entity_key`-produced
   key, never a hand dict. Reverse-apply reproduces the live defect (passed 0,
   dropped > 0 under `Follow('anon:…')`). The glance-on-mint arms (210 step 5)
   still pass. `tests/rules/test_perception_gaze.py`'s key-set assertion
   carries `who` on both builders.

4. **The replay arm** (gx10-1): the golden replays on its recordings, because
   `perception/` is in the span (FULL on gx10-1 by the classifier; on gx10-2
   the replays skip and say so).

5. **The publish line** (gx10-1): after the restart, with Ryan or any person in
   frame unrecognised, the first `follow` policy on an `anon:` target with the
   relay's `passed` climbing and `dropped` not (the readable instrument for
   "the knob is on AND frames reach the body", brief 149 item 3), and the head's
   yaw range over that span from `body.pose`'s pose fields (not its `who` stamp,
   which brief 225 repairs); counts with their queries. If the gallery is fixed
   first and nobody unrecognised is in frame, the read is recorded OWED with its
   query, never manufactured.

## Acceptance

Results 224 with step 0's premises, the body's parser verdict with its line,
steps 1 to 3 landed with the flipped test and the reverse-apply red, the replay
arm's line from gx10-1, the publish read, and the 3.1 audit row moved in the same
push as the code (the planning session writes 3.1's prose line at the landing).
One receipt on gx10-2 (FULL by the span), announced to gx10-1 with its tree and
due time; the replay arm and the restart gx10-1's. Report once at done. Order on
gx10-2: 224 FIRST after the 209-plus-221 push lands (it is the robot's live
behaviour in front of him tonight), then 222, 223, 207, 199, results 205.

LANDED AND DONE 2026-10-19 02:16Z (gx10-2): on origin at dbc4511d (not the pre-rebase f893c05a), gates224 FULL green on tree 43cfc5ce (01:06:15Z to 02:12:01Z, 5 gates 0, 9,391 passed plus 14 skipped reconciled per file to six new arms), pushed by `--push-docs-union` with the planning session's docs-only incoming (0 read dependencies, union lint 0). Steps 1 to 3 and 7 as written; step 6 taken as the latch validating itself against the live policy, rejecting but never replacing a good reading (results 224 section 6, accepted); no body version, no deploy, no clock threaded (step 0). The 3.1 audit row IN THE TREE, NOT YET LIVE; the live reading is gx10-1's at 227's restart and needs somebody unrecognised in frame, OWED while the robot is off. Two premises of this brief did not survive: step 6's census ('166 of 195 explore rows, mean age 154.5 s') was read over the boot-race window with zero pushes and is the degenerate case, not a rate (the healthy leg after 21:53Z: 4,214 rows, latch age p50 0.066 s, none over 60 s); and step 7's `anon:` key space was decorative, its arm reaching the rung through a label `frame_who` prefixed to `id:anon:...`.

CORRECTION 2026-10-19 11:52Z (gx10-2, on gx10-1's read): 224's latch fix HAS NEVER RUN. dbc4511d is in none of the three boot commits that 210 step 4's arrivals ran on; 0 post-224 pose rows against a 32,237-row control differing only in the id bound, the body off since 03:47:52Z. Results 224's figures are pre-224 code throughout; the fix is live since the 06:11Z restart and UNMEASURED, not working; its first real read is the Pi's reconnection.
