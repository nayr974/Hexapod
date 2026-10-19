# 224: a face in conversation is followed whether or not it has a name

Box: gx10-2 (builds). Brief: `docs/tasks/224-a-face-in-conversation-is-followed-whether-or-not-it-has-a-name.md`.
Serves `docs/architecture/personality.md` section 3.1 (the gaze policy) and
section 2.1 (the room model's keying). Audit row moved: 3.1.

## 1. Step 0: the premises re-read against the tree

Read at 2026-10-19T00:4xZ on origin `b52498fa`, worktree clean. Every line
below was opened in this hour; the two that do not reproduce as cited are
named in 1.7.

### 1.1 The two frame builders

`perception/gaze.py:441` `build_target` and `brain/body/v2.py:515`
`build_gaze_target` write the SAME eight keys plus an optional ninth:

    type, ts, frame_ts, target, ttl_ms, track_id, label, confidence   (+ image)

Neither carries a roster key. `tests/rules/test_perception_gaze.py:632`
(`assert set(mine) == set(theirs)`) is the equality that holds them together,
with three sibling assertions at `:634`, `:635`, `:637` for release, hold and
hold-release. The duplication is deliberate and `build_target`'s own docstring
says why: `perception` may take no dependency on `brain`, so the key-set test
is the only thing keeping the two from drifting.

### 1.2 `frame_who` and the match

`gaze_policy.py:444-485`. Three answers and no fourth: `id:<label>` when the
frame carries a non-empty string `label`, else `track:<track_id>` when
`track_id` is an `int` (and not a `bool`), else `None`. The match is
`gaze_policy.py:873`:

    passes = (policy.who is None or who == policy.who) and not resting

So `Follow('anon:1b7ef7')` compares `anon:1b7ef7` against `track:7` and drops
every frame. Confirmed by construction, not by inference: `frame_who` cannot
spell `anon:` at all.

### 1.3 The pinned limitation

`tests/rules/test_social_gaze_policy.py:917`
`test_an_unnamed_person_still_cannot_be_followed` asserts, under
`Follow("anon:deadbeef")` against an unnamed face, `passed == 0` and
`dropped > 0`. Its docstring already names the fix that is NOT wanted
(letting an unmatched frame pass) and says a later fix goes red deliberately.

### 1.4 THE BRIEF'S OPEN QUESTION ON THE PERCEPTION SIDE, ANSWERED: THE ENTITY ALREADY CARRIES THE ROSTER KEY

The brief asked whether the gaze stage's entity carries the roster key or
whether the stage must ask `people.entity_key(track, now)` for it, "and with
which clock". **Neither: `PersonEntity.key` (`people.py:242`) IS that key, and
the gaze stage already holds the entity.**

The chain, read end to end:

* `people.py:860` `key = entity_key(track, now)`, immediately passed to
  `:861` `self._bind(key, track, now, ...)`.
* `_bind` (`:1063`) stores it: `:1170` `PersonEntity(key=key, ...)` on birth,
  and `:1098` `moving.key = key` when a live track migrates rungs. There is no
  third writer of the field.
* `GazeStage.select` (`gaze.py:955`) returns a value straight out of
  `self.persons.people.entities` (`:965`, filtered at `:986-987`), i.e. a
  `PersonEntity`, and `emit_target` (`gaze.py:999`) receives it as `entity`.

So step 1's "perception's from `entity_key` (the same function the room row
uses, never a second ladder)" is satisfied by writing `who=entity.key` at the
`build_target` call site (`gaze.py:1027-1037`). **No clock is threaded, no
`people` reference is added to the gaze stage, and no second ladder exists to
drift** -- the frame's key becomes the same object the room row was keyed by,
by identity rather than by agreement. That is strictly better than the
`entity_key(track, now)` the brief offered as the alternative, which would
have re-derived the key from the track at a different instant than the one the
row was bound at.

### 1.5 THE BRIEF'S OTHER OPEN QUESTION, ANSWERED: THE PI IGNORES AN UNKNOWN KEY, SO NO BODY VERSION AND NO DEPLOY

Two witnesses, the code and the contract:

* `body/src/body/frames.py:900-916` builds `Target` field by field with
  `target.get("yaw_deg")`, `frame.get("ttl_ms")`, `frame.get("track_id")`,
  `frame.get("label")`, `frame.get("image")` and so on. A grep across
  `body/src/body/` for `set(frame)`, `frame.keys()`, `unknown`, `ALLOWED` and
  `reject` returns **no key-set validation anywhere**.
* The contract says the same thing in its own words at
  `docs/contracts/body-protocol-v2.md:374-377`: "Every field is read with
  `.get`, so extra fields are ignored and missing fields take the per-frame
  default. Unchanged from v1 2.2, and it is what lets v2 add fields to v1
  frames without a break."

**So contract 4.10.1 can gain `who` with no `body` version bump, no wheel, and
no deploy from gx10-1.** The deployed 0.8.10 ignores the new key. The brief's
conditional ("if it refuses them, `body` gains the optional field ... gx10-1
builds and deploys the wheel") is DISCHARGED, not deferred, and step 5's
publish line does not wait on a deploy.

### 1.6 The two steps added by brief 225's reading

* **Step 6.** `gaze_relay.py:1845-1852` `gaze_target()` returns
  `self.last_target`, written ONLY at `:1838` inside `_push`, initialised
  `(None, None, None)` at `:1282`. Confirmed: under `Follow` or `Glance` with
  no frames reaching the push path, the pose row keeps reporting the last
  stamp `_push` wrote. The live read the fix should use is the one
  `_drop_watch` already takes at `:1441-1442`
  (`policy = self.policy.policy; who = getattr(policy, "who", None)`).
* **Step 7.** `GLANCE_KEY_SPACES = ("id:", "anon:")` at `gaze_policy.py:197`,
  consumed at `:839` (`if not who.startswith(GLANCE_KEY_SPACES)`) and pinned
  at `tests/rules/test_social_gaze_arrival_glance.py:171`. Confirmed: the
  `anon:` half is unreachable today, because the `who` it tests comes from
  `frame_who`, which cannot spell `anon:`.

### 1.7 Lines that do not reproduce as the brief cites them

Both are citations to a TRUE sentence at the wrong kind of line; neither
changes the brief's subject.

1. **`people.py:396-398` for the `anon:` ladder.** Those lines are
   `entity_key`'s DOCSTRING stating the ladder. The implementation is
   `people.py:562-566` (`return f"id:{name}"` / `return f"anon:{track.pid}"` /
   `return f"tr:{track.track_id}"`), 166 lines below, behind a docstring that
   has grown to carry the 2026-10-13 demotion table.
2. **`gaze_policy.py:871-873` for the match.** The `passes` assignment is
   `:873` alone; `:871-872` are `passes = False` and the `isinstance` guard.

`gaze.py:441-480` (`build_target`), `gaze.py:1018-1040` (the call site, with
`build_target(` at `:1027` and `label=entity.identity` at `:1035`),
`gaze_policy.py:444-485` (`frame_who`), `gaze_relay.py:1845-1852` and `:1838`,
and `tests/rules/test_social_gaze_policy.py:917` all reproduce exactly.

## 2. Step 1: the frame carries the roster key

Contract 4.10.1 gains `who`, written by both builders and declared in the
frozen schema.

* `perception/gaze.py:build_target` and `brain/body/v2.py:build_gaze_target`
  each take `who: str | None = None` and write `"who": who`
  **unconditionally**, null when the caller has none. Not `if who is not
  None`: a key that vanishes when it is null collapses "no roster key" and
  "this producer does not publish one" into one blank, which is the fault
  `gaze_policy.py`'s own policy snapshot had (CLAUDE.md, 2026-10-13). The
  key-set test asserts the null case on both builders.
* The call site is `gaze.py:1043`, `who=entity.key` — the entity's own key,
  per section 1.4. Read as a plain attribute like `bbox`, `track_id` and
  `identity` beside it, **not** `getattr(entity, "key", None)`: a safe
  default over a duck-typed argument can never report absent, so a stage
  handed the wrong object would publish a null `who` for ever and read
  exactly like an unkeyed person (the `RestWatcher`/`RestScalar` fault,
  CLAUDE.md 2026-10-14).
* `synthetic_target` (`gaze_policy.py`) is unchanged and leaves `who` null:
  a relay-made frame is about no person, which is what null means.
* The contract's prose (`body-protocol-v2.md` 4.10.1) and
  `body-protocol-v2.schema.json`'s `$defs/gaze` both declare it as
  `["string", "null"]`. The schema was already `additionalProperties: true`,
  so the field validated before it was declared; it is declared anyway,
  because a field the schema tolerates and does not name is a field the next
  reader has to discover from a wire dump.

**THE BODY IS UNTOUCHED AND NO DEPLOY IS OWED** (section 1.5). `body/`'s
version is not bumped, no wheel is built, and gx10-1 deploys nothing for 224.

## 3. Step 2: the reader follows the key

`frame_who` (`gaze_policy.py`) returns the frame's `who` when it is a
non-empty string, and otherwise falls back to the old ladder, `id:<label>`
then `track:<track_id>`.

**THE FALLBACK IS FOR A BRAIN RESTARTED BEFORE PERCEPTION, AND IS NOT A
SECOND LADDER.** The two processes publish independently, so a brain on this
code can be handed frames built by a perception that predates it; those have
no `who` and the old reading is all they can support. A frame that carries
`who` is read by it alone.

`Follow` and `Glance` match on it unchanged (`gaze_policy.py:873`'s `passes`
is untouched): the fix is the frame, not a looser matcher. `tr:` stays
excluded from the glance-on-mint (`GLANCE_KEY_SPACES`, 210's rule) and from
the arrival wake. Whether a `Follow('tr:…')` is ever RENDERED is the moment's
business — its roster is the scene's people, `id:` and `anon:` — and is
recorded as read, not changed here, per the brief.

## 4. Step 3: the tests

### 4.1 The pinned limitation, flipped

`test_an_unnamed_person_still_cannot_be_followed` becomes
`test_an_unnamed_person_is_followed_once_the_frame_carries_the_roster_key`,
with its docstring rewritten to say what changed and why.

**THE FIXTURE REACHES THE `anon:` RUNG THROUGH PRODUCTION, NOT A HAND DICT.**
The rig's unnamed face has no embedding, so the gallery's own mint path (a
cluster reaching `MINT_FRAMES`) cannot run in it, and the person sits on the
BOTTOM rung as `tr:<hex>` — which is a finding in itself, because it means
the pre-224 arm had been passing against `tr:`, not the `anon:` its docstring
described. The new helper `mint_anon` sets the pid on the `Track` — the one
attribute the gallery path would set — and then ticks the real `PeopleModel`,
so `entity_key`'s ladder and `_bind`'s migration are both production's. It
asserts what the room really did rather than formatting the key itself:

    assert set(rig.persons.people.entities) == {key}
    assert rig.persons.people.key_migrated_up == 1

A helper that merely spelled `f"anon:{pid}"` would agree with a wrong
`entity_key`, and this is the fixture that has to be able to disagree with
the code.

### 4.2 The refusal the flip must not have cost

`test_a_frame_for_another_anon_person_is_still_dropped`: `anon:aaaaaa` under
`Follow('anon:bbbbbb')` is dropped, `passed == 0`. Without it the flip is
satisfiable by a matcher that passes everything, which is the cure the old
docstring refused by name. It is also a reverse-apply CONTROL: it is green on
both trees, because the fix is the frame.

### 4.3 The other arms

* `test_the_bottom_rung_is_carried_too_and_is_not_the_wire_integer` — `tr:`
  arrives as the tracker's own hex, not the contract's integer, so the frame
  and `people.entity_key` agree by construction.
* `test_a_frame_from_an_older_perception_still_reads_by_the_old_ladder` —
  built by CALLING the real builder and then deleting the key, so it stays a
  real 4.10.1 frame minus one field and cannot drift from the writer's shape.
* `test_a_null_who_from_a_keyed_producer_is_not_rewritten_into_a_label_key` —
  the key is present and null, pinning the unconditional write.
* `tests/rules/test_perception_gaze.py`'s key-set assertion now passes `who`
  to both builders and asserts the key AND the value, because both builders
  could drop it together and the set comparison would still be equal.

## 5. Step 7: the glance's `anon:` key space was decorative

`GLANCE_KEY_SPACES = ("id:", "anon:")` needed no code change, and its test
did. `test_BOTH_MINTED_SPACES_COUNT_AND_NOTHING_ELSE_DOES` drove its `anon:`
case by putting the literal `"anon:450ed9"` in the frame's **label**, which
`frame_who` prefixed into `id:anon:450ed9` — a string that clears the
allowlist through `id:`. **Both of its cases were exercising one member, and
the arm would have stayed green with `GLANCE_KEY_SPACES == ("id:",)`.**

Fixed by driving it through `who` from perception's real builder
(`built_face`), with `tr:` added as the member that must NOT glance. And the
claim is DRIVEN rather than asserted:
`test_THE_ANON_MEMBER_IS_SEEN_TO_BE_LOAD_BEARING` monkeypatches the module
attribute to `("id:",)` and requires the `anon:` frame to stop drawing a
glance, with `id:` still working under the narrowed set so the failure is
attributable to the member removed. A check is seen to fail before it is
trusted.

## 6. Step 6: the pose row's latch outlived its policy

`gaze_relay.gaze_target()` returned `self.last_target` raw, and that latch is
written ONLY inside `_push`. Under a `Follow` or `Glance` that pushed nothing
— which is exactly the state 224 fixes — the row kept reporting the previous
`explore` stamp: 166 of 195 `explore` rows outside the two windows explore
was in force, mean age 154.5 s, max 336.9 s.

**THE CHOICE, AND WHY IT IS NOT THE BRIEF'S LITERAL ONE.** The brief said to
return the live kind and `who` off `self.policy.policy` with the latched
instant third. Taken literally that blanks `who` on every ordinary row: under
`Explore` and `FOLLOW_ANY` the policy names nobody while the frames name
Ryan, and the frame's `who` is the field the 2026-10-13 reading found useful
and `_push`'s own docstring calls the one the pose row wants. It would also
leave `last_target[0]` with no reader — a dead field.

So the latch VALIDATES ITSELF against the policy in force, using the kind it
already records, and the validation may only ever REJECT a latch, never
replace a good one:

* the kind is read live off the policy (a kind cannot be stale);
* the latched `who` and instant are used only while the latched kind IS the
  live kind **and**, where the live policy names somebody, the latch is about
  that same person — the second clause catches `Follow(A)` replaced by
  `Follow(B)` with no push since, which a kind-only check cannot see;
* otherwise the answer is the live policy's `who` with **`None` for the
  instant**: "this policy is in force and has aimed the head at nobody yet",
  a sentence the row could not previously say.

`who_at` is its own field on `body_pose`, so a null instant stays readable
and a latency join finds nothing to join on, which is correct.

One existing arm changed meaning and was updated rather than deleted:
`test_THE_RELAYS_OWN_METHOD_HAS_THE_SHAPE_THE_DOUBLE_ABOVE_RETURNS` asserted
three Nones before any command, which said both "nothing has been aimed" and,
wrongly, "no policy is in force". It now asserts `(RYAN, "follow", None)`.
`test_A_POLICY_THAT_HAS_PUSHED_NOTHING_DOES_NOT_REPORT_THE_LAST_ONES_STAMP`
is the new arm, with both ways a latch outlives its policy driven separately.

## 7. Reverse-apply: the defect reproduced on the pre-224 tree

`bench/224/reverse_apply.py`, the EIGHTH hand copy of a harness
`tools/reverse_apply.py` (task 199) would own. Run against `origin/main`
(`b52498fa`): **4 arms, 4 reproduced, 0 still green.** Every red an anchored
`FAILED`, none a collection `ERROR`.

| arm | reverted | result |
|---|---|---|
| probe | — (pre-224 reader exec'd, real post-224 frame) | `frame_who` → `'track:7'` for a frame whose key is `anon:1b7ef7`; pre-224 `build_target` declares no `who` |
| 1 the READER alone | `gaze_policy.py` | 4 failed |
| 2 the WRITER alone | `gaze.py`, `v2.py` | 7 failed |
| 3 the POSE latch | `gaze_relay.py` | 2 failed |

Each half of the fix is driven ALONE, because one arm reverting everything
cannot tell a load-bearing change from a passenger. Three guards the harness
carries:

* a **sanity line either side** of every switch (`post-224 1 -> pre-224 0`
  and so on), asserted to DIFFER, so an honest count of the wrong tree stops
  the run instead of printing +0;
* the **controls re-run on the PRE tree** inside each arm — still green on
  all three — so an arm that reddened everything would be scored as having
  measured a broken tree, not this fix;
* **restore asserted on the RESULT**: bytes-equal to the snapshot AND the
  `git diff` byte-identical to what it was before the arm, with the baseline
  printed as DIRTY or CLEAN so a reader can tell which.

The probe needed one fix worth recording: a module exec'd outside
`sys.modules` dies at the first `@dataclass` with `AttributeError: 'NoneType'
object has no attribute '__dict__'`, because dataclasses resolve
`sys.modules[cls.__module__].__dict__` to read annotations. That reads like
the old source being broken rather than the probe's own wiring. It is
registered only while it executes and popped in a `finally`, so nothing else
in the process can see the old reader.
