# Results 167: the reply's own emotion tag stops aiming the head

**Box:** gx10-2. **Brief:** `docs/tasks/167-the-emotion-tap-passes-facing.md`
(planning session, 2026-10-13 ~23:5xZ). **Worked:** 2026-10-14, 00:1xZ to
00:4xZ. **Raw:** `bench/152/reverse_apply.py` (arms `tap_facing`,
`tap_wiring`).

`v2.build_emotion` has two production callers and task 164 guarded one. This
guards the other. **It does not explain Ryan's 23:42Z report**, and §0 is why —
the emotion is exonerated on three independent grounds and the cause is
upstream of both this module and the social layer.

No robot, no restart, nothing deployed: the publishing restart is gx10-1's.

---

## 0. Ryan's report, and what the rows say it was not

His words, 2026-10-13 23:42Z: *"the robot just bugged out where it said 'Hey,
you're back'. After or during the speech / happy animation, the robot wildly
looked down and right and stopped tracking my face for about 15 seconds (even
though the console showed it detected, it did not center it to my track) and
stayed frozen in place with only its antenna moving. After 15 seconds or so it
resumed tracking normally."*

**THE EMOTION DID NOT AIM HIS HEAD, ON THREE INDEPENDENT GROUNDS**, and I
reported the opposite before checking any of them:

1. **Ordering.** The head's excursion is at 23:40:04.711; the `body.emotion`
   row is at 23:40:06.141, **1.430 s later** — gx10-1's own arithmetic over
   its own two stamps, which it re-ran itself when we started marking
   provenance. The head was already moving before the emotion row existed.
2. **Sign.** `happy`'s head pull is `StaticPull(CH_HEAD_PITCH, -0.55, 2.0,
   lifetime_s=3.0)` at `emotion_specs.py:296`, and the file spells its own
   convention at `:251`: **`-pitch = up`**. The comment above happy's block
   says *"the up-tilt holds then linearly fades over 3 s"*. The pull is chin-UP
   and his head went down.
3. **Channel.** `happy` carries no `CH_HEAD_YAW` pull in any spec, and the
   excursion had 25-55 deg of yaw in it.

**The freeze is a different mechanism and is not ours to fix here.** gx10-1's
measurement, re-run by it directly and not by an agent: the head motionless
23:40:12.420 -> 23:40:39.869, **27.449 s**, over a denominator of 40 `body.pose`
rows in `[23:39:30, 23:41:00)`. **Two independent witnesses agree to the
millisecond** — the row's own computed `held_s` and the difference of the two
row stamps — so the figure does not rest on `held_s` being trustworthy.
`pose_seq` advanced 249 over those 27.449 s, 9.071/s.

**PROVENANCE IS MARKED THROUGHOUT THIS SECTION**, because the two boxes spent
part of the night mistaking each other's relayed figures for independently run
ones. Five tiers, gx10-1's scheme: *(measured here)*, *(agent-measured,
verified at source)*, *(agent-measured, not independently run)*, *(from the
other box's message)*, *(from the record)*. Everything in §0 is gx10-1's and
the tier is named where it is not the first.
The shell's face-lost machine accounts for it — `attention.py:59`
`FACE_LOST_DELAY_S = 5.0`, `gaze.py:167` `CALM_HOLD_S = 30.0`, and `gaze.py:838`
is literally `if elapsed_s >= FACE_LOST_DELAY_S + CALM_HOLD_S:` — a 35.0 s
envelope that the freeze sat inside, ending on re-acquisition rather than on
the timer.

**And the chain behind THAT ends upstream of this module.** Each step has its
own evidence and the last is the root:

| | what | evidence |
|---|---|---|
| 1 | perception held TWO live keys for one man | `person.enter anon:4d3e23` 23:39:31.959 and `person.enter key='id:Ryan' pid='450ed9'` 23:40:03.383, both present until 23:40:39.808 |
| 2 | and wrote no migration between them | `was_key` and `retired_from` absent on both rows; **0** `person.key_migrated` since the restart against 1,323 all-time and 48 in 24 h, so the zero is a read and not a blind instrument |
| 3 | so the focus follower never ran | `_apply_migrations` (`moment.py:2545`) keys off exactly those two names |
| 4 | and `best_focus` kept the accumulated key | `moment.py:848-855` is `if f > best[1]` — strictly greater — and the old key had 31.4 s of accumulation against a fresh one |
| 5 | so the policy still said `Follow('anon:4d3e23')` | and `gaze_policy.py:704`'s `passes = policy.who is None or who == policy.who` correctly dropped every `id:Ryan` frame |
| 6 | the shell then froze the head | and released 2 ms after `person.leave anon:4d3e23`, when `best_focus` could finally return the new key |

**Nothing in the social layer was wrong.** `best_focus` returned the
highest-focus present person, which is its job; the comparison at `:704`
refused another key's frames, which is the only thing a targeted policy does —
and a fix there (a suffix match, or passing anything labelled) would delete the
guard rather than repair the pointer. I checked and discarded my own first
hypothesis on the way: `HoldState.refuse` (`gaze_relay.py:580-588`) branches on
the policy's KIND alone and `HOLD_KEEPS = {"follow", "away"}` returns None, so
the conversation hold would have passed a re-target straight through.

The root — why perception carried two keys for one man without asserting a
migration — is **brief 168**, gx10-1's, with the policy item as its first
element.

---

## 1. The seam: one reader, asked at emit

`EmotionTap` takes `in_conversation: Callable[[], bool] | None` and asks it at
**emit**, not at parse: a tag may be anchored and held for a run whose audio has
not started, so the honest question is whether a conversation is in progress
when the frame actually goes, which is when the head would move.

**The reading has exactly one speller.** `scene.in_conversation(store)` is new
and is the only place `conversation.state in CONVERSATION_ACTIVE_STATES` is
evaluated outside the tick that already holds the row. Two call sites spelling
it would be the two-spellings fault with the one reading the whole social layer
shares, which `moment.py:1782-1789` already argues against for the first
consumer. Pinned by a test that walks the production packages for the
constant's name and asserts it appears in exactly three files: `rows.py` where
it is defined, `scene.py` where the helper reads it, and `moment.py` where the
tick uses the row it already has.

**An absent or unreadable reading animates in full**, which is Ryan's rule at
`moment.py:1802-1803` — he asked for the full ranges back, so a missing reading
must fall on the side of animating, never of flattening. Driven three ways: no
callable at all, a row that is not a dict, a row with no conversation block;
each with a positive control so the three are not an empty instrument.

The wiring is pinned by AST — the one `emotion_tap(` call in `app.py` must
pass `in_conversation`, and the value must not be a `Constant`, because a
literal there would be the boot's answer for ever.

---

## 2. Step 2's question, answered by the writer instead of the row

The brief asks whether the conversation row reads active at a presence-trigger
reply's **first tag**, before widening the clause. **The row is in the brain's
store on gx10-1 and this box never touches it**, so I reduced the question to
one the writer can answer here — which is the stronger form anyway, because it
covers every case rather than one sample:

`conversation_block` derives `state` from `runs_in_flight`, `speaking` and
`onset_busy` and nothing else, so its reachable input space is 2x2x2 and is
enumerated whole. **Every combination with a run in flight, audio out, or an
onset is an ACTIVE state**; only all-three-false is `idle`. A reply's first tag
rides an `assistant_delta` of that reply's own run, which is PENDING or
STREAMING and therefore non-terminal, which is what `_runs_in_flight`
(`console/api.py:2233-2244`) counts — the latest state per `run_id`, the quiet
gate's own shape — inside a 900 s window that cannot exclude a reply of
seconds.

**So the brief's second clause is not needed and is not added.** Widening to "a
run is speaking to a present person" would have been a guess, and
`rows.py:101-108` records exactly why not to touch that set on an assumption:
a fifth state would become active by derivation with nobody choosing.

---

## 3. The pin moves to the writer population, with no exceptions

164's walk asserted every production `.initiate(` caller passed
`in_conversation`. It was green while this writer passed nothing, because
`EmotionTap` reaches `build_emotion` without going near `initiate`: a correct
census of the ACT path and the wrong population for the frame. The census that
answers "can an emotion frame leave here unguarded" is **every call to the
thing that builds one**, and that set has two members.

`test_EVERY_WRITER_OF_AN_EMOTION_FRAME_PASSES_FACING` walks the four production
packages by AST, asserts its own denominator (>= 2 writers, so an empty walk
cannot pass), and has **no exceptions** — 166 would have landed one for
`emotion.py:503` and 167 fixes the site instead. A companion pins the writer set
to exactly `bid.py` and `emotion.py`, so a third writer is a red rather than a
silent pass.

---

## 4. The tap's frame, all the way to the head

164's magnitude arm set the flag by hand. This one sets it from **a reply's
text and a scene row**, and carries the frame through `build_emotion`, the
body's wire parse, and the real integrator at the header's own method (47 Hz,
head seeded on the face, worst over 6 s, the 60/15 bearing):

| scene | frame | head yaw | head pitch | body's `facing_off` |
|---|---|---|---|---|
| a run in flight | `facing: false` | the no-rules floor | the no-rules floor | 1 |
| idle | no `facing` key | — | the full chin-up | 0 |

Under the withheld arm every row sits on the `confused` row, which carries no
motion rules at all — the channel is **given up, not rationed**, which is the
distinction 0.8.9's 3 deg bound failed and which Ryan's revert was about. At
idle the animation is intact, asserted as more than ten times the floor rather
than merely non-zero, because a flattened idle animation is the regression
0.8.10 was reverted to avoid.

Red pre-fix, two arms in `bench/152/reverse_apply.py`: `tap_facing` (the
`facing=facing` argument removed) reds with *"the reply's tag went out as
{...no facing key...}"*, and `tap_wiring` (the `app.py` argument removed) reds
with *"app.py builds the tap without the reading"* — 164's own fault one task
later, which is why the construction is pinned at all.

---

## 5. The after-instrument, and why its zero is currently meaningless

**`motion.emotion.facing_off` cannot move on this path until this lands**, and
gx10-1 established why at the writer: `build_emotion` OMITS the key when
`facing` is true (the `anchor_samples` pattern), and the body's `_read_facing`
(`consumer.py:312-349`) is an allowlist that counts only an explicit `false`.
So the live `facing_off = 0` over `applied = 326` — a zero gx10-1 read itself,
over a denominator that is **agent-measured and not independently run**, and
which counts the facing reads one-for-one **unless `queue_emotion` raises**
(verified here: `consumer.py:303-308` has the read, the queue call and the
increment with no `try`/`except` between `:290` and `:312`, so a raise would
undercount) — is a **true zero answering a different question** — "did a composed act withhold the channels", not "did the
reply path engage". Pinned here by
`test_build_emotion_OMITS_THE_KEY_WHEN_IT_IS_TRUE` so the after-read is never
taken against an instrument that cannot move.

**After this lands it becomes valid**, because the tap puts the key on the wire
on that path for the first time. The obligation for gx10-1's step line: on the
first greeting during a conversation after the publish, **`facing_off` must
MOVE**, and a 0 then means the fix is not reaching the wire — not that nothing
qualified.

**And the brain now counts its own side**, so the two can disagree:
`facing_withheld`, `facing_full` and `facing_unreadable` on the tap's snapshot.
Brain says "I withheld N", body says "I received N falses"; **a wire that lost
them is invisible to either counter alone**, which is the
`samples_out`-against-`cleared_samples` lesson spent before it costs a reading
rather than after. `facing_unreadable` is the callable raising, which keeps the
full animation and must never be silent.

One zero quoted nowhere: `facing` appears on 0 of 1,595,604 ledger rows, which
is blind rather than evidence — `_write_row`'s key list has no slot for it.

---

## 5a. The after-instrument has MOVED, and the doc's zero is now stale

§5 said `facing_off` "was 0 before this landed and will stay 0 until a reply is
spoken with a conversation active", and called its zero meaningless until then.
**It has moved.** Read 2026-10-14 06:50Z from the Pi's `:8765/status` on `body`
0.8.10 (gx10-1, measured there):

| | |
|---|---|
| `motion.emotion.facing_off` | **16** |
| `applied` | 392 |
| `facing_bad` / `unknown_tag` / `cleared` | 0 / 0 / 0 |
| `last_tag` | `thinking` |

**4.1 % of emotion applications withheld the facing channels**, which is the
tap asking `in_conversation` at EMIT and the body honouring it — the whole
mechanism, end to end, on the robot. `facing_bad 0` beside it says no frame
carried an unreadable `facing` key, so the 16 are decisions and not parse
failures. The zero is no longer the reading; this number is, and it is the first
evidence from the robot rather than from the frames this tree builds.

**AND THE CITATION IN §4 WAS WRONG WHEN IT WAS WRITTEN, which is a different
fault from a stale one.** It said the wiring was "at `app.py:2205`". At 167's
own commit `cd9b9c00` the `emotion_tap(` call was at `:2209` and its
`in_conversation=` argument at `:2219`; `:2205` was mid-way through an unrelated
TASK 44 comment, and today it is a blank line. The same number went into
`moment.py`'s new comment, into brief 167, and a third number (`app.py:2195`)
into my own handoff message — **three numbers for one argument, none of them
ever right** (gx10-1's census, verified here at source: the one `emotion_tap(`
call is at `:2304`, its argument at `:2314`).

The mechanism is worth naming because it is not the rot we have been logging.
167 ADDED six comment lines immediately above `moment.py`'s expression and then
cited the line number it had read BEFORE its own edit — so
`moment.py:1804-1805` now points at 167's own comment *about* the thing it was
trying to cite. A citation taken from a pre-edit read of the file you are
editing is wrong at birth, and every later move (147 B.2 pushed the `app.py`
site another +95) is a second layer on a pointer that never resolved once. The
repair is not a fourth number: it is to name **the one `emotion_tap(` call in
`app.py`**, which this task's own AST test already pins, so the citation cannot
rot. The four code-side sites are gx10-1's in its current window; brief 167's
`moment.py:1804-1805` is the planning session's file and is reported to it with
the verified numbers rather than edited here.

## 6. What this does not claim, and what is owed

* **It does not explain his report.** The emotion is exonerated (§0); what the
  fix stops is a reply's animation AIMING the head, which the spec's own
  comment says it was built to do — *"Target -0.55 near the soft limit with
  weight 2.0 to dominate gaze tracking"*. That justifies the task on its own
  terms and is not a claim about 23:42Z.
* **On today's robot the effect is bounded by `lifetime_s=3.0`** on happy's
  head pull: the pull this withholds is a ~3 s event per tagged reply, not a
  15 s one. The antennas, which carry no lifetime, run to roughly 61.8 s at the
  applied alpha 0.533 and are untouched by this — that is the half of his
  sentence the emotion does explain, and it is not a fault.
* **The 9.636 s during which the head was held 25-55 deg UP before the lurch is
  unexplained**, by gx10-1's reading and by mine, and is left unexplained here
  rather than given a plausible voice. It is now MEASURED rather than inferred
  (gx10-1, directly): `id=1594012 23:40:04.711Z moving=1 was=0 held_s=9.636`,
  so the head was motionless from roughly 23:39:55.075. A measured bound on an
  unexplained thing is worth more than a plausible mechanism for it.
* **`passed`/`policy_dropped` for that window are unrecoverable**:
  `gaze_relay.ReachWindow` publishes them to `/health` and to no row, and the
  window is hours old. Its own docstring cites the 2026-10-09 22-against-8,429
  reading as its reason for existing, so an instrument built from that lesson
  still could not answer this question an hour later. Worth a line in whichever
  brief takes the policy fault.
* **Brief 168** (gx10-1's) owns the root: why perception carried two live keys
  for one man with no migration between them.

## 7. The receipt, and the one thing a green receipt here does not cover

`gates167b`, run as a transient `--user` unit with an ABSOLUTE path and
`WorkingDirectory=/home/ryan/repos/Hexapod` (gx10-2's own `gates157` died 0.0 s
in at exit 127 the day before from a relative path, and `--collect` then reaped
the unit so `is-active` read `inactive` and an empty output directory looked
like "still starting"). Its first log line was read before it was called
started.

| | |
|---|---|
| window | 2026-10-14T01:32:29Z -> 02:27:42Z (measured here, `date -u` in the same call) |
| tree | `2d9bf636e13a2c3add2a115b2e62d0a273496799`, HEAD `3e16d852`, dirty 0 |
| verdict | `sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0` |
| unit exit | 0 (computed from the same `$rcs` the line is printed from, so this is one instrument in two spellings and NOT a second witness) |
| test | 8,425 passed, 24 skipped, 2 deselected, 1 xfailed |
| test-overlay | 34 passed — the `cv2` importorskip file, which no `make test` total has ever covered |
| test-orders | 8,425 × 3 orders, anchored-FAILED 0, anchored-ERROR 0 |
| test-clock | its own `--check` verdict, "the 5 known artefacts and nothing else", at +30, +180 and +400 |
| census | foreign=0 at all five gate boundaries |
| nvrm | 0 in-window against 1,527 since boot by the SAME `--since` mechanism — the non-zero control that says the bound works and the window really was quiet |

**THE GREEN IS SCOPED, AND TWO OF THE SCOPES MATTER HERE.** The `live` marker
is deselected by nothing, and the receipt stops Tier A before its gates by
design, so the 11 `live` tests skip inside every receipt and are OUT OF SCOPE
by count, not by passing. And nothing in this receipt ran on the Pi: every
assertion in section 4 is about the frame this tree BUILDS and the body code's
treatment of it, read from the body source at 0.8.10. The robot's own
`facing_off` counter was 0 before this landed and will stay 0 until a reply is
spoken with a conversation active, which is section 5's point — the
after-instrument's zero is meaningless until the first such reply, and the
publish step line reads that first unit of real work rather than "0 ERROR in
the first minute".

**The push.** Landed `4d2eebd2` at 2026-10-14T02:28:52Z, asserted by
`merge-base --is-ancestor HEAD origin/main` after a fetch and by `%cI`, never
by the push command's exit code or by `%aI`. Incoming at the push: 4 paths
(CLAUDE.md, the handoff, RYAN-DECISIONS, `docs/tasks/169`), computed against
`merge-base HEAD origin/main` = `78317072` and never HEAD; `tools/union_check.py`
exit 0 with 336 files scanned and 0 read dependencies, its 2 non-Python
mentions read by hand as prose comments; `make lint` on the union tree
`a5f061a7` exit 0 over 586 tracked files. Zero incoming code paths, so the
receipted tree and the pushed tree differ only by those four documents.
