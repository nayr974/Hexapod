# Task 176: asleep, the head drifts to a centred sleep pose instead of following a face (gx10-1)

Box: gx10-1 (`brain/src/brain/body/gaze_policy.py` is brain code; the publish
is a brain restart on the box that runs it, and the live read needs Ryan in
frame, which only gx10-1's box sees). Results:
`docs/results/176-asleep-the-head-drifts-to-centre.md`. Author: the planning
session, 2026-10-14. Ruled by Ryan, RYAN-DECISIONS 68, verbatim: "68: no, it
should drift into a sleep pose with head centered." **Serves
`docs/architecture/personality.md` section 3.1** (reflex and the gaze policy).

## The fault (read in the hour this brief was written)

- `gaze_policy.py:740-742` (`_step`): `if resting and isinstance(policy,
  (Explore, Away, Orient)): return self._asleep(at)`. The resting stop covers
  the three idle policies only; `Follow` and `Glance` fall through to the
  tracking branches below, by the deliberate 2026-10-02 choice the method's
  docstring records ("a face being tracked ... NOT scaled and not silenced").
  gx10-2's 171 test showed that asleep the policy is an UNTARGETED
  `Follow(None)` at focus 1.0, so an asleep robot tracks whoever is in frame.
- `resting` is the one boolean (`:194-209`, `W < rest_at` entering, the
  hysteresis band on exit), the same predicate the quiet doors use after 171
  and decision 69; the sleep rule uses it and no depth threshold.

## Steps

1. **Asleep, every policy stops.** The resting stop at `:741` covers `Follow`
   and `Glance` too (the tuple becomes every policy class, or the isinstance
   goes and the branch reads `if resting:`); `_asleep(at)` is what runs. Read
   `_asleep` first: it must produce a DRIFT to centre (yaw 0, pitch at the
   body's rest pitch) over seconds at the resting slew, never a snap and never
   a hold at the last face target (the 27-second freeze he reported on 10-13
   was a follow that stopped moving with a face present; a stop that looks
   like a freeze is the fault, not the fix). If `_asleep` today holds the last
   target, it gains the drift, with the period a named constant beside the
   explore period and the body's breathing fade left to the body.
2. **Wake restores the follow.** On `resting` going false the policy in
   force resumes from the face's last known yaw as the check-in branch already
   does (`:746-751`); a wake with a face in frame reaches the face inside one
   explore period. The new-person wake and the voice wake (decision 67's wake
   set) are the two drives.
3. **Fixtures by the production path**: the scalar driven to `resting` by its
   own `_recompute` with `w` strictly below `rest_at` (171's lesson: never the
   boundary value), a `Follow('id:Ryan')` and a `Glance` installed, face
   frames arriving every tick; assert the head's commanded yaw converges on 0
   within the drift period and that `counts` records the ticks held; then the
   wake, asserting the follow resumes and the first post-wake goal is the face.
   Reverse-apply shows the head following the face while resting (the
   defect) in the results.
4. **The docstring's 2026-10-02 sentence goes**, replaced by the ruling with
   its date; `counts` gains nothing new (the existing resting-held tick
   counter covers it, `:484`).
5. **Publish** with a gated brain restart; the step line reads the policy
   snapshot's `rest` block and `policy` kind. **The live read needs him in
   frame and asleep**, so the results carry it as pending with the query, and
   it is read the next time he is there; nothing waits on him before the
   restart.

## Out of scope

- Decision 69 (when asleep starts) stays at its default, full sleep.
- The body's sleep pose itself (breathing fade, eye dimming) is the body's
  and already runs at rest.

## Acceptance

- Results 176 with the reverse-apply reading, the drift and wake fixtures,
  the restart's step line; the live reading pending by name.
- Report once at done.
