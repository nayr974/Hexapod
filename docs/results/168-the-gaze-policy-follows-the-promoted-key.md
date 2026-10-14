# Results 168: the gaze policy's held `who` and the roster promotion (gx10-1)

Brief: `docs/tasks/168-the-gaze-policy-follows-the-promoted-key.md`.
Box: gx10-1. Worktree `/home/ryan/Repos/hexapod-168`, branch
`task-168-gaze-promotion`, from `93fc80f2`. Written 2026-10-14 (`date -u` in
the same call as the gates below). Author: gx10-1's agent, under the planning
session's brief; nothing here is Ryan's word.

Every figure below is marked **[measured]** (by this session, with the command),
**[brief]** (read from brief 168 or its covering message and not re-derived) or
**[record]** (from `docs/results/` or CLAUDE.md).

---

## 0. What shipped, and what it does NOT fix

Three halves, and the first of them is a test and no production change.

| item | change | live? |
|---|---|---|
| 1 | `tests/rules/test_social_gaze_promotion.py`, 6 tests. NO production change. | n/a (tests) |
| 2 | `gaze_relay.DropWatch` + `body.gaze_drop` row + `/health` block + sink in `app.py` | **committed, NOT restarted** |
| 3 | `GazeConsumer.snapshot()["attention"]` in `body/` | **committed, NOT built, NOT deployed** |
| 4 | this file | — |

**None of it changes what the robot does.** Item 1 is a test; item 2 writes a
row and publishes a `/health` block; item 3 publishes a `/status` block. The
27.449 s freeze is NOT fixed by any of them, and neither is its cause.

**THE CAUSE IS PERCEPTION'S AND IT IS STILL OPEN.** The chain terminates at a
`person.key_migrated` row that was never written **[brief]**. The repair at the
root is RYAN-DECISIONS 60's — `people.entity_key` tests the track's status word
where `track.carried_identity(now)` is what it means — and this task touches
none of it.

---

## 1. Three pieces of correct code, deliberately untouched

Recorded here because they are the most likely thing for the next reader to
"fix", and because item 1's control tests exist partly to stop that.

| site | why a reader will suspect it | why it is correct |
|---|---|---|
| `gaze_policy.py:704`/`:706` | it is the line that dropped every frame | refusing another key's frames is the ONLY thing a targeted policy does; passing an unmatched frame removes `Away`, `Glance` and a named `Follow` at once |
| `Moment.best_focus` (`moment.py:848`) | it kept answering the retired key | it returned the highest-focus PRESENT person, which is its contract, over a level nothing had moved |
| `MomentTask._apply_migrations` (`moment.py:2550`) | it "did not run" | there was no row to drain. Had one existed it WOULD have moved the level (`moment.py:900-917`: the anon key's 31.4 s against a fresh one, so `decay(leaving) > decay(staying)`) and the fault could not have occurred **[brief]** |

Driven as a mutant: making the follower key-agnostic (`passes = True` in the
`Follow` arm) reds three of the six tests in the new file. See §5, arm M4.

---

## 2. Item 1 — the test that reds by removing the row

`tests/rules/test_social_gaze_promotion.py`, 6 tests, **no production change**.

### 2.1 Why the existing tests could not catch this

`test_social_focus_raise.py` already has five migration tests. Every one of
them re-keys the roster so the promoted key is the ONLY person present — and on
that fixture `MomentTask.tick` raises `id:Ryan` directly and renders
`Follow('id:Ryan')` **with no migration row at all**.
`test_A_LEVEL_UNDER_A_RETIRED_KEY_MOVES_TO_THE_SURVIVING_ONE` asserts
`migrated == 0` and `migrations_stale >= 1` and says so in its own text
**[measured]**. That is the where-a-wrong-rule-and-a-right-one-agree fixture:
the tidiest input.

**The discriminating fixture is the live one: BOTH KEYS PRESENT AT ONCE**, the
retired one holding the accumulated level. It is the only shape in which the
row is load-bearing.

### 2.2 The rig

The chain is `tests/rules/test_body_gaze_relay.py`'s `Rig` — perception's real
`GazeStage` writing its real `GazeDocument`, the real `GazeRelay` polling it,
the real hub, the real body applier and consumer, every frame validated against
the frozen v2 schema — with `SceneTask`, `Moment` and `MomentTask` bolted on at
the SAME clock. One dial, because the relay's staleness horizon and the
moment's decay are the same box's clock in production.

Assertions are on the FRAMES, not on the policy's name: `policy: follow` with
nothing moving is exactly what this fault looked like from outside, twice
(2026-10-09's `passed` 22 / `dropped` 8,429 **[record]**, and this one).

### 2.3 Both directions

* **Promotion `anon: -> id:`** — the row makes the policy follow `id:Ryan` and
  his frames pass **from the first frame**, reaching `state.target.label`.
* **Demotion `id: -> anon:`** (RYAN-DECISIONS 60) — the row makes the policy
  follow `anon:450ed9`; without it `best_focus` answers `(None, 0.0)` and the
  policy falls to **Explore with him in frame**, which is decision 60's own
  recorded symptom **[record]**.

**WHAT THE DEMOTION DIRECTION CANNOT ASSERT, and the brief's wording cannot be
met literally here.** The covering message asks that `id:Label` frames pass
from the first frame in BOTH directions. In the demotion direction that is
structurally impossible: a demoted person has no name on the wire, so
`frame_who()` answers `track:<int>` and a `Follow('anon:…')` refuses his frames
however correctly the level followed the key. That is the half of the
2026-10-09 repair deliberately left undone and pinned by
`test_social_gaze_policy.py::test_an_unnamed_person_still_cannot_be_followed`
**[record]**. The demotion test therefore asserts the POLICY's `who` and then
asserts the frames are still refused **with the counter pair as the witness**,
so the file states the limitation rather than implying the direction is whole.

---

## 3. Item 2 — the counter pair reaches a row

### 3.1 The census, re-derived on this box

The brief's claim was checked rather than carried **[measured, 2026-10-14,
read-only on `~/.local/share/hexapod/hexapod.db`, 1,283,670,016 bytes]**:

```sql
SELECT COUNT(*) FROM ledger;                                   -- 1,610,842
SELECT json_extract(json,'$.event') AS e, COUNT(*) FROM ledger
  WHERE e LIKE '%gaze%' OR e LIKE '%relay%' GROUP BY e;        -- social.gaze_policy 12,861
SELECT COUNT(*) FROM ledger WHERE json LIKE '%policy_dropped%';-- 0
SELECT COUNT(*) FROM ledger
  WHERE json_extract(json,'$.event')='body.gaze_drop';         -- 0
-- the control, so the zeros above are absence and not a blind query:
SELECT json_extract(json,'$.event') AS e, COUNT(*) FROM ledger
  WHERE e LIKE 'body.%' GROUP BY e ORDER BY 2 DESC LIMIT 8;
--   body.pose 761,732 | body.doa 211,809 | body.rest 7,793 | body.touch 2,474
--   body.sfx 1,900 | body.emotion 1,035 | body.speaker 540 | body.gesture 65
```

So: the pair reached no row, `body.gaze_drop` is a new name, and the census is
not blind. The brief's `12,749` is the same table hours earlier — the count
moves, which is why the §6 citations carry their date.

### 3.2 The design

`gaze_relay.DropWatch`, polled from `GazeRelay.poll` after the document and
after the policy's own tick. **One row per CHANGE of the drop state**, never per
tick: at ~8 Hz a per-tick row is 691,200 a day, and on change a 36-second drop
is exactly two rows.

Three readings, only two of which are a state — `offered = passed +
policy_dropped` over the span:

| reading | meaning |
|---|---|
| `offered == 0` | **BLIND.** Counted as `blind_polls`, changes no state. A zero refusal count against zero offers is the free zero. |
| `offered > 0, passed == 0` | DROPPING |
| `offered > 0, passed > 0` | NOT DROPPING |

The row (`row_keys.GAZE_DROP_WRITES`, asserted by EQUALITY):
`event, dropping, policy, policy_who, frame_who, offered, passed,
policy_dropped, for_s, polls, blind_polls, transitions`.

**Both whos, always present, null when there is none** — the conditional-key
fault `social.gaze_policy`'s own `who` carries. **No bearing and no pose**:
`describe()`'s rule. `/health` gains `body.gaze_relay.reaching.dropping`, which
carries **no person key** (`ConversationHold.snapshot`'s reason: the block is
printed in the console's Raw card).

**The span a row describes is `[the previous change, this one]`, inclusive of
the poll that flipped it.** Stated in the code because a reader would guess:
the row ENDING a drop carries the drop's own refusals and the frames that ended
it, so twelve refusals read as `1 + 11` across the pair and not `0 + 12`.

Source `gateway`, writer `brain.body.gaze_relay`, both constants. `gateway` is
excluded from `recall.LEDGER_SOURCES`, so none of it is ever put in front of
the model as a memory — asserted in the test.

### 3.3 A finding, from a test of mine that was refuted

**`policy_dropped` IS NOT FACE-ONLY.** A target-less RELEASE frame
(`{"target": None}`) is neither a hold nor a face target, so `on_frame` falls
through to `who = self.last_face_who` and a named `Follow` refuses it exactly as
it refuses another person's face. So under a named `Follow` an **empty room can
read `dropping: true` off one frame**.

Found because this test's first version asserted the opposite and failed
**[measured]**. It is kept rather than "fixed": the brief is explicit that item
2 is "an existing pair made durable at state changes", not a new counter, and a
face-only counter would be a second instrument that could disagree with
`/health`'s. It is also a real behaviour fact — a release the body never
receives is a body whose face-lost machine never starts. The discriminators a
reader has are already on the two surfaces: `offered`/`polls` on the row (an
empty room is one frame, a real drop is hundreds) and `feed.condition` on
`/health`. Pinned by
`test_a_refused_RELEASE_counts_as_a_drop_and_that_is_stated_not_hidden`.

### 3.4 Two things the watcher does that the brief did not ask for

* **The baseline is ZERO, not the first poll.** A watcher that adopted its
  baseline from the first read would swallow that poll's frames — and the first
  poll after a brain start is the one that says whether the policy this process
  booted with passes anything. Pinned: 12 polls of an absent feed read
  `blind_polls == 12`, not 11.
* **A counter that reset is the tell.** `GazeRelay.policy` can be replaced
  wholesale (every test that installs a policy does it), which starts a fresh
  `DriverCounts` at zero and would otherwise make every delta negative for the
  rest of the process — `offered` permanently below zero, read as a blind feed,
  the instrument silently dead. The watcher re-baselines and counts it
  (`resets`, on `/health`).

---

## 4. Item 3 — the attention phase is surfaced (body half)

`GazeConsumer.snapshot()` gains ONE top-level key, `attention`, with five keys
inside it, all present in every phase:

```
attention: {phase, released_at, released_age_s, face_lost_delay_s, calm_hold_s}
```

**Read from the running robot BEFORE the change [measured, 2026-10-14, GET
`http://192.168.88.2:8765/status`]:** `app = "body"`, `version = "0.8.10"`,
`motion.gaze` has **12 keys** — `acquires, body_follow, fallback, hold,
hold_releases, holds, local_tracker_suppressed, lock_drops, locked_track_id,
looks, releases, target_track_id` — no `attention`, `releases = 630`
(the brief's 576 is the same counter hours earlier), `target_track_id = null`.
So the four states were indistinguishable from outside and `releases`, a bare
count, cannot date a release. **The live robot still reads 12 keys: this is
committed and NOT deployed.**

The four states, and the pair that separates them:

| reading | state |
|---|---|
| `phase` null, `released_at` null | never tracked, OR on a face right now — `target_track_id`, already published, is the discriminator |
| `phase: "waiting"` | inside `face_lost_delay_s`; weight decaying 1.0 → 0.0 |
| `phase: "past"`, age < 35.0 | CALM_HOLD: weight 0, head drifting home, no scanning |
| `phase: "past"`, age ≥ 35.0 | past the envelope; the head is `idle.py`'s |

**`released_age_s` is computed in the process and not left to the reader**, for
the cross-host clock rule: the Pi runs BST and the GX10s run UTC, so a reader
subtracting `released_at` from its own clock is an hour out and would read every
CALM_HOLD as past-envelope. The two envelope constants travel with the block so
it can be classified without the source.

**One refactor of correct code, named.** `_waiting_phase` now reads a new
`_released_s()` and `snapshot` reads the same one, so the phase and the age
cannot be two spellings of one elapsed that drift apart. Behaviour is
unchanged; pinned by
`test_the_published_phase_and_the_published_age_are_ONE_elapsed`, driven red by
a mutant that gives the age its own arithmetic (§5, arm M10).

**A privacy test that first passed for the wrong reason.** The assertion "no
`yaw` anywhere in `snapshot()`" was green — because no hold was in force in its
fixture. `motion.gaze.hold` DOES publish `yaw_deg` and `pitch_deg` whenever a
hold stands (a commanded hold the brain sent, on `/status` since task 38). That
predates this item, is unchanged here, and is recorded rather than quietly
altered under a task about a phase. The test now asserts the ATTENTION BLOCK
carries no angle **in a fixture where a hold IS in force**, with the whole
snapshot as the control.

---

## 5. Red first: every property driven red separately

Each arm reverse-applies ONE named mutation with an **anchor-uniqueness
assertion before the write**, drops the module's `.pyc` on both sides (the
same-second stale-bytecode trap), asserts the four packages resolve inside this
worktree, runs ONE named test, restores, and **asserts the bytes equal the
snapshot** — not `git diff --quiet`, which equals "restored" only on a
committed baseline. Every arm restored byte-identical, verified by sha256.
Harness: `bench/168/red.py`, whose repo root is derived from `__file__` and not
spelled.

**THE UNIQUENESS ASSERTION EARNED ITS PLACE TWICE, both times here.** First on
M2, whose two-line assertion block is shared with the demotion test. Then on
M1/M2 on the re-run from the committed copy: the bare call
`migration_row(rig.store, key=RYAN_KEY, retired_from=ANON_KEY)` had become
non-unique when the census test (§3) was added after the arm was written, so
the anchor would have mutated the wrong test and scored a hole that was another
test's silence. Both anchors are now two-line and include their own comment.
A HARNESS CRASH NOW EXITS 2, not 1: under the naive convention a stale anchor
reports "the test did not fail", which reads as a hole in the suite and is the
opposite of the truth.

Every arm below was re-run from the committed `bench/168/red.py` after that
fix, so the file in the repo is the file that ran.

| arm | mutation | test that reds | verdict |
|---|---|---|---|
| M1 | the promotion `migration_row` call deleted | promotion test | `assert 0 == 1` on `migration_rows` |
| M2 | M1, plus the bookkeeping asserts removed so the run reaches the frames | promotion test | **`the first frame after the promotion was refused: (0, 1) (passed, dropped) under Follow(who='anon:4d3e23')`** |
| M3 | the demotion `migration_row` call deleted | demotion test | `assert 0 == 1` on `migration_rows` |
| M4 | `passes = True` in the `Follow` arm — the "fix" a reader would make | 3 of 6 in the new file | the control arms really guard `:704`/`:706` |
| M5 | the on-change guard removed (a per-tick writer) | on-change test | `12 rows for one state change over 12 polls` |
| M6 | both whos added only when non-None | conditional-key test | `'policy_who' in {...}` fails |
| M7 | the blind-poll guard removed | free-zero test | a row written over an absent feed |
| M8 | the phase key omitted when null | every-phase test | `Extra items in the right set: 'phase'` |
| M9 | `snapshot` never calls `_waiting_phase` | 3 body tests | `assert None == 'waiting'` |
| M10 | the age given its own arithmetic (+0.6 s) | one-elapsed test | `assert 'waiting' == 'past'` at 4999 ms |

M4 is the one that matters for §1: the promotion test stays GREEN under it (its
frames pass either way), and only the control arms notice. That is why the
controls exist.

---

## 6. The open questions — recorded, nothing proposed

Per the brief: these are recorded with their numbers and **no proposal is made
for any of them**.

**OQ-1. The 9.636 s of held, motionless, chin-up head BEFORE the lurch.**
`body.pose` edge at 23:40:04.711Z with `held_s = 9.636`, the head 25–55° UP on
the WIRE convention (+pitch = UP; the channels are the opposite,
`headframe.py:103-106` negates, and wire rest pitch is −5.0° from
`manager.py:147`) **[brief]**. Nothing in the tree accounts for it.

**OQ-2. The ~4.1 s between `person.enter id:Ryan` (23:40:03.383Z) and the
release (≈23:40:07.5Z) during which frames evidently still passed** **[brief]**.

**OQ-3. What the `turn_request` + 2 ms coincidence at 23:40:04.711Z is**
**[brief]**.

**OQ-4. Whether the 47 Hz motion loop ran through the freeze.** **No windowed
instrument exists.** `pose_seq` at 9.071/s proves the Pi's 10 Hz poll and the
link, not the loop **[brief]**. Item 3 does not answer this either: the
`attention` block is a phase and a stamp, not a loop rate.

---

## 7. 167's after-instrument, and why its zero answers a different question

`facing_off` is brief 167's after-instrument **only once the tap sends
`facing`**. Today it is structurally unreachable on the tap path:
`brain/body/emotion.py:503` passes no `facing`, `body/v2.py` omits the key when
True, and `consumer.py:312-349` counts only `is False` **[brief]**. So its 0
over `applied = 326` is a TRUE zero that answers a different question, and is
not evidence about facing. It becomes valid the moment the tap sends `facing`.

---

## 8. Where this brief was wrong, and where I deviated

1. **"The row keys declared in both `row_keys.py` modules" (Acceptance) cannot
   be met and should not be.** No `body.*` event is mirrored:
   `perception/row_keys.py` has no `BODY_EVENTS` and no `BODY_*_EVENT` at all
   **[measured]**. `test_row_keys.py`'s `MIRRORED` is derived from
   `vars(perception.row_keys)`, so a name declared in perception ALONE is what
   reds; declaring a brain-only row there would assert a shape the two
   processes do not share. Declared in `brain/row_keys.py` only, and the
   deviation is asserted by
   `test_the_row_is_declared_and_wears_the_source_a_census_can_find`.
2. **Brief step 1 asks for a production change ("a `Follow` or `Glance` holding
   the OLD key is re-keyed … or `passes` compares … through the roster's
   current spelling") and the covering message says the social side needs
   none.** The message governs where it is not silent, so item 1 is a test
   only. Recorded because the two documents disagree and a later reader will
   find step 1 unimplemented.
3. **`_waiting_phase` is at `gaze.py:513`, not the brief's `:496-504`** (that
   range is its body) **[measured]**. `snapshot()` is at `:729`. CORRECTION,
   2026-10-14: this item first said `:490` and `:710`, and both figures were
   already stale at the commit that published them -- my own `09a03515`
   extracted `_released_s` and inserted it ahead of `_waiting_phase`, so the
   sentence described the tree one commit back, and `:490` now lands on
   `_released_s`'s own `def`. The item's point is unchanged: the brief cited
   the body and not the `def`. What locates these is the name --
   `grep -n 'def _waiting_phase' body/src/body/motion/gaze.py` -- and the
   numbers above are good only at `3023a9ff`.
4. **Counts that moved under the brief, all in the same direction and none
   changing a ruling** **[measured]**: `social.gaze_policy` 12,861 rows with
   1,372 carrying `$.who` (10.7 %) against the brief's 12,749 / 1,332 (10.4 %);
   `releases` 630 on the live robot against 576.
5. **The brief's step 3 says `/status` `motion.gaze` has 12 keys — confirmed
   exactly, from the robot** **[measured]**.

### Not done, and why

* **No deploy of anything.** No wheel built, no app restarted, no service
  touched, nothing pushed. Item 3 rides the next body wheel with the camera
  watcher's ordering precondition, which is unchanged and untouched here.
* **No body version bump.** The body version lives in four places (pyproject,
  the module header, `tests/test_import_smoke.py`'s VERSIONS map, `uv.lock`);
  bumping it is part of a wheel build, which is not this task's.
* **`policy_dropped` left counting refused releases** — §3.3, with the reason.
* **`motion.gaze.hold`'s commanded pose left on `/status`** — §4, pre-existing
  and out of scope.
* **Nothing touched in `turn/states.py` or `context/history.py`.** The brief's
  hazard (`SOCIAL_SOURCE` spelled twice, `mind_loop/deliver.py:64` importing
  one and `context/history.py:222` re-spelling the other, both render sites
  attributing the `else` to Ryan) was read and avoided: no source name is added
  or changed by any of this. That is 163's work.

---

## 9. Gates

Worktree `/home/ryan/Repos/hexapod-168`. Guard asserted in the same call as
each run: all four of `brain`, `perception`, `body`, `mind` resolve inside the
worktree, including under `uv run`.

| gate | result |
|---|---|
| `make lint` | **exit 0.** ruff: all checks passed. shadow-lint: 588 files clean from `git ls-files`, 2 lines carry `# shadow-lint: ignore` |
| `make test`, run 1 (04:01–04:09Z) | **exit 0.** row-keys lint clean; **8,448 passed, 23 skipped, 2 deselected, 1 xfailed** of 8,474 collected, 472.60 s; then the replay gate alone, **2 passed, 1 skipped, 8,471 deselected** of 8,474, 20.24 s. Anchored `^FAILED `/`^ERROR `: **0** |
| `make test`, run 2 on the COMMITTED tree (04:26–04:34Z) | **exit 2. 1 failed, 8,447 passed, 23 skipped, 2 deselected, 1 xfailed**, 462.26 s. Anchored `^FAILED `: **1**, and it is NOT this task's — see §9.1 |
| `make test-overlay` | **exit 0. 34 passed** of 34, 26.71 s (`tests/rules/test_perception_sev.py` under `opencv-python-headless==5.0.0.93` — the 34 that `make test` cannot collect) |

### 9.1 The one red, and why it is the box and not this tree

`tests/test_four_gates.py::test_DRIVEN_NEGATIVE_a_live_bound_over_a_quiet_window`.
**Reported as a red, not explained away, and NOT re-run until it went green.**

It is one of CLAUDE.md's own named faults — *a contract test whose verdict
depends on the BOX's runtime state* — and it is pre-existing:

* `tests/test_four_gates.py`, `tools/four_gates.sh` and `tools/box_census.sh`
  are **byte-identical to the branch point `93fc80f2`**
  (`git diff --stat 93fc80f2..HEAD --` on all three: empty) and my four commits
  name none of them (`git log --name-only 93fc80f2..HEAD | grep -c
  four_gates` = 0) **[measured]**.
* It passed in run 1 of the same code tree, 25 minutes earlier.
* It is reproducibly red **2 of 2** when run alone right now **[measured]**.

The cause, read from the box in the same call as this sentence **[measured,
2026-10-14T04:34:21Z]**: the test derives its window from the last NVRM kernel
line's own stamp (correctly — a literal date would be the stamp a clock walks
past) and asserts the window 60 s after it holds OTHER kernel lines, *"or this
zero is a broken bound wearing the same face as a quiet box"*. The last NVRM
line is epoch `1791951295` = **2026-10-14T04:14:55Z**, the window therefore
opens at 04:15:55Z, and `journalctl -k --since @1791951355 | wc -l` is **0**
against **1,511** kernel lines this boot. So the assertion is correct and
unsatisfiable: the NVRM line is the newest kernel line on this box, and the
test goes green again the moment the kernel logs anything at all.

The NVRM line itself (7 this boot) is the box's recorded GPU-context condition
and is not evidence about this tree; nothing in this task touches CUDA.

**So `make test` on the committed tree is 1 failed / 8,447 passed, and I am not
reporting it as green.** What I can assert is narrower and is what the
evidence supports: zero anchored failures in anything this task changed, over
two whole-tree runs plus every targeted run.

**THE `live` SET WAS NOT VACUOUS IN THIS RUN, which it is in every receipt.**
Nothing deselects the `live` marker (`tests/conftest.py` has no
`pytest_collection_modifyitems`), and a four-gate receipt STOPS Tier A before
its gates by design, so the 11 live tests — 5 in `tests/rules/test_context.py`,
5 in `tests/rules/test_enrolment_wake_replay.py`, 1 in
`tests/contract/test_model_gateway.py` **[measured, `pytest -m live
--collect-only`]** — skip inside every receipt **[record]**. This was NOT a
receipt: `make test` was run directly, as the brief asked, with Tier A up and
untouched, and **at least 2 of the 11 really ran** — proven by the artefacts
they wrote, `bench/08/live/20261014T040832Z/{context-align,align-with-tools}.txt`,
which name Tier A at `http://127.0.0.1:18300/tokenize`, model
`qwen3.8-flash-next` **[measured]**. That traffic is `/tokenize` only: no
completion, no session, no speech, nothing sent to the robot. The exact
ran/skipped split inside the 11 is NOT known — the `-q` log carries no skip
reasons — so "at least 2" is the honest figure and not a count.

**+15 collected tests**, measured per file: `test_body_gaze_relay.py` 45 → 51
test functions (68 collected), `test_gaze_consumer.py` 34 → 37 (37 collected),
`test_social_gaze_promotion.py` new, 6. The pre-change whole-tree total was not
measured on this tree, so no before/after total is claimed.

**`.venv` in the worktree: none, before or after any gate** (`du -sh .venv`
after `make lint`, `make test` and `make test-overlay`: no such directory). The
two guards were exported in the same statement as every `make` call.

**The live install, before and after:**

```
ecf7a632328ca39b016e827be9b26d6fcfd166517496e5134e237c34a0b858d2  _editable_impl_body.pth
74a52cf07e20ad19bb0adccd267b00ea3d6f1e631dd8eadd3b389a17637dd183  _editable_impl_brain.pth
30109e33ee9b15014311c21d931af2c670e4f269b0ea3e0b0acd5509980c7867  _editable_impl_mind.pth
52d413a589a5e3b76f23284b9f75aa4fb483e01dfc5e5d4532c483c942b5fced  _editable_impl_perception.pth
```

Identical in both reads, and to the four expected prefixes.

## 10. Window cost

No window was taken: no service was stopped, started or restarted, no engine
outage, no app restart, nothing sent to the robot. The only touch of the robot
was one allowlisted `GET http://192.168.88.2:8765/status`. Cost to Ryan's
turns: **zero by construction**, there being no interval in which anything was
down.
