# 159 — the resurrection guard covers a CARRIED identity, not only a voted one

**Box: gx10-1.** Worktree `/home/ryan/Repos/hexapod-key`, branch
`task-159-resurrection`, from HEAD `af5e4cd5` (clean). Python 3.12.14, kernel
6.17.0-1032-nvidia. All work 2026-10-13 10:30–11:0xZ. Nothing committed,
nothing pushed, nothing restarted — the orchestrating session owns those.

## The change

`perception/src/perception/track.py`, Phase 2 of `TrackManager.assign`, one
line of code and the comment that explains it:

```
-                if dead.status == STATUS_KNOWN:
+                if dead.carried_identity(now) is not None:
```

Pre-fix the guard sat at `track.py:1125` and post-fix the `if` is at
`track.py:1165` (the 40 added lines are the comment block at `:1122-1164`).
The cosine refusal it gates is unchanged: `cosine(dead.embedding,
det.embedding) < RESURRECT_MIN_COS` → `continue`, now at `:1168`.

shas: pre-fix `fcf08c788c7b283fbe14ffec9ebc04bf52e0114ba234c7d74c8609042711d3ea`
(byte-identical to `git show HEAD:perception/src/perception/track.py`),
post-fix `5a6c4210806448bbfa9038e385fef3d94943d7db2c433a232622c715815c3c80`.

### It is a STRICT SUPERSET of the test it replaces, and that is a proof

This matters because it is what makes arms B and D unchanged *by construction*
rather than by a measurement that happened to come out that way.
`recompute`'s only two `STATUS_KNOWN` assignments (`track.py:851`, `:857`) both
set a non-empty label, and a falsy `best_label` gets `best_share = 0.0` at
`:842` so it can never clear `LABEL_AGREEMENT` — therefore `known` with no
label is unreachable, and `status == STATUS_KNOWN` **implies**
`carried_identity(now) is not None` (`:686`). So no resurrection that was
refused before is admitted now, and keeping `dead.status == STATUS_KNOWN or …`
would have been redundancy rather than defence in depth (CLAUDE.md's
redundancy-or-depth discriminator: no test can see the difference).

### The live/dead asymmetry, stated at the site as the brief asked

`in_identity_linger` has **no clock for a LIVE track** (`if self.dead_at is
None: return True`, deliberately — twenty minutes of a hand over the face must
not expire, results 36), so `carried_identity` is **unbounded** where
`entity_key` reads it and **bounded** here, because every track in
`self.graveyard` has `dead_at` set and the dead branch's `IDENTITY_LINGER_S`
arithmetic applies. Both halves are written into the comment at the site and
pinned by arm E.

## The five arms, measured on the real stage

Driven through `PersonsStage.assign_stage`/`update_stage` with the real
`Gallery` and `MATCH_THRESHOLD`, at the unit's own 8 Hz. **Every vector is
synthetic** (`RYAN`/`HAND`/`STRANGER` are axis vectors from task 36 H's rig;
`HAND`'s 0.30 is results 36's measured 0.267–0.330 hand-occlusion band). No
real embedding, gallery vector or per-person cosine is in any fixture or in
this file. Overlap is reported as a threshold crossing only: every returning
detection is at the dead track's own bbox, so IoU is 1.0 against
`RESURRECT_IOU` 0.2 — no coordinate is recorded.

| arm | dead track | returning face | cos vs `dead.embedding` | before | after |
|---|---|---|---|---|---|
| **A** | `uncertain`, carries "Ryan" | stranger | 0.0000 (< 0.40) | **RESURRECTED** — same `track_id`, pid and `was_known_as` inherited, `in_view == ['id:Ryan']` | **REFUSED** — fresh track, `in_view == ['tr:…']`, pid not inherited, `was_known_as` None |
| **B** | `known` (control) | stranger | 0.0000 (< 0.40) | REFUSED | REFUSED (unchanged, and structurally so) |
| **C** | `uncertain`, carries "Ryan" | **the same face** | 1.0000 (≥ 0.40) | RESURRECTED | **RESURRECTED** — same `track_id`, same pid, `was_known_as` intact, `in_view == ['id:Ryan']` |
| **C2** | `uncertain`, carries "Ryan" | **him, face now clear** | 0.3000 (< 0.40) | RESURRECTED | **REFUSED** — fresh track, **same pid**, `id:Ryan` back at 2.000 s |
| **D** | no carried identity | same face | 1.0000 | RESURRECTED | RESURRECTED (unchanged) |
| **D2** | no carried identity | different face | 0.0000 | RESURRECTED | RESURRECTED (unchanged) — the untidy half, and this change's scope asserted |
| **E** | linger EXPIRED | — | — | **UNREACHABLE at this site** | unreachable (pinned) |

**ARM C IS THE ACCEPTANCE CRITERION AND IT PASSES.** Arm A alone is satisfied
by a guard that refuses everything, which would forget him every time he turned
his head; C is where a correct guard and a refuse-everything guard part, and it
resurrects at cosine 1.0 while A is refused at 0.0. **The stop condition did
not fire**: the criterion that separates the same face returning from a
stranger arriving is the one rules 4 already used for a `known` death, applied
unchanged — the cosine of the returning detection against **the dead track's
own last embedding** (`_apply` assigns `track.embedding = det.embedding` at `:1245`
outright, no EMA, so it is the last thing the camera saw). It is a continuity
test, not a gallery test.

**The second stop condition did not fire either**: nothing here touches the
association scoring. `ASSIGN_ALPHA_IOU` 0.4, `ASSIGN_BETA_EMBEDDING` 0.6 and
`ASSIGN_COMBINED_THRESHOLD` 0.30 (`track.py:198-199`, derivation at `:220`) are
untouched, so phantom suppression and the churn metric are not reached.

### Arm E is unreachable, by an ordering of two constants

`:1117` skips any dead track with `(now - dead_at) >= RESURRECT_WINDOW_S`
(30.0 s); `in_identity_linger`'s dead branch holds while `(now - dead_at) <=
IDENTITY_LINGER_S` (600.0 s) off the **same stamp**. 30 < 600, so every dead
track that reaches the guard is inside its linger and the carried identity
cannot have expired here; `GRAVEYARD_PURGE_S` (300.0 s) removes the object long
before 600 s as well. Driven and read:

```
  dead_age_s  in_window  in_linger  carried
         0.0       True       True     Ryan
        25.0       True       True     Ryan
        29.0       True       True     Ryan
        31.0      False       True     Ryan
       299.0      False       True     Ryan
       601.0      False      False     None
```

No row is both `in_window` and expired. Pinned by an assertion on the two
constants, so raising `RESURRECT_WINDOW_S` past `IDENTITY_LINGER_S` goes red
and the expiry earns a real arm.

### Arm C2 is the cost this change imposes, and it was measured, not argued

The guard separates on appearance **across the gap**, so it cannot tell "the
same man, who has since taken his hand down" from a stranger. His track dies
`uncertain` holding a hand-occluded vector; he returns face clear; that is
cosine 0.30 against what the camera last saw, below the 0.40 bar. Pre-fix that
resurrected. Now it is refused — and what it costs, driven:

* **2.000 s**, which is `KNOWN_MIN_AGE_S`, from his return to `in_view ==
  ['id:Ryan']` again (roster read `[]` to 0.875 s, `anon:<pid>` from 1.0 s,
  `id:Ryan` at 2.0 s);
* **not his identity, and not his pid** — the anonymous ledger re-matched his
  clear face to the bank it already held, so the fresh track carries the SAME
  pid. No re-mint, so no re-greet.

Set against: a stranger wearing `id:Ryan` for as long as a resurrected track
lives. **That is the trade, taken deliberately, and it is the same cost rules
4's `known` branch has always paid for the same reason** — the change makes the
`uncertain` case behave like the `known` one, which is the brief's goal.

**The lever that would remove even that 2 s is named and NOT taken**, so the
next reader finds the option and not just the cost: the detection carries the
gallery's own verdict (`det.match.label`, which `_apply` already reads at
`track.py:1248`), so Phase 2 could admit a resurrection whose match *names* the
identity the dead track carries. That reaches the gallery into Phase 2, is a
different change from this brief's, and is not in it.

## ABSORPTION ONTO A LIVE TRACK IS **NOT** CLOSED BY THIS TASK

Stated plainly because nobody should read 159 as making the rung safe by
itself. Phase 1 scores `ASSIGN_ALPHA_IOU*iou + ASSIGN_BETA_EMBEDDING*cos >=
0.30` (`track.py:1094-1096`), so an overlap of 1.0 contributes **0.4 and clears
the bar on geometry alone**, whatever the embedding says. A stranger detected
at the bbox Ryan's **live** track occupies joins that `track_id`, keeps his
pid, has `misses == 0`, and `carried_identity` answers "Ryan". No threshold
closes it (results 36 Part F: his own bank spreads to 0.4215 while 15 of 68
phantoms clear 0.40). Ryan ruled it an accepted risk on 2026-10-13
(RYAN-DECISIONS 62: *"this is an edge case that seems unlikely to be a
practical concern"*), it is documented by
`test_a_stranger_on_his_live_track_inherits_his_key_which_ryan_accepted`, and
159 does not touch it. 159 closes the **discontinuous** path only.

## The red run, on pre-fix code

Tests written first, run against `track.py` sha `fcf08c78…` (`diff -q` against
`git show HEAD:…` identical in the same call). 20 collected, 18 passed, **2
anchored `FAILED`**:

```
FAILED tests/rules/test_perception_entity_key_rung.py::test_a_stranger_may_not_wear_his_key_by_resurrecting_his_dead_track
FAILED tests/rules/test_perception_entity_key_rung.py::test_his_own_return_with_a_changed_face_costs_two_seconds_and_not_his_pid
```

Arm A's assertion, verbatim — **the defect itself, reproduced on the committed
pre-fix code**, not a mutant of the fix:

```
>       assert arm[0].track_id != his_tid, (
            "A STRANGER MUST NOT INHERIT HIS TRACK BY THIS ROUTE. Brief 159: the "
            "cosine refusal now applies to a CARRIED identity and not only to a "
            "voted one, so a face at cosine 0.0 gets its own track")
E       AssertionError: A STRANGER MUST NOT INHERIT HIS TRACK BY THIS ROUTE. …
E       assert 'ea4d3c' != 'ea4d3c'
tests/rules/test_perception_entity_key_rung.py:501: AssertionError
```

Arm C2's, the behaviour change:

```
>       assert back[0].track_id != his_tid, (
            "refused: his own face, but not the one that died here")
E       AssertionError: refused: his own face, but not the one that died here
E       assert 'c4edff' != 'c4edff'
tests/rules/test_perception_entity_key_rung.py:604: AssertionError
```

**Arms B, C, D and E pass on pre-fix code**, which is correct and is what they
are for: they are regression pins that must hold on both sides. Arm C cannot go
red pre-fix by construction (pre-fix there is no guard at all to refuse it), so
arm A is the red and arm C is the acceptance — the two are different jobs.

`git stash` was not used. Revert was from a `cp -p` copy, and the full cycle
was driven and proven:

* pre-fix copy `fcf08c78…` = `git show HEAD:<path>` = the working file, three-way
  `sha256sum` equal and `diff -q` silent;
* reverted to it, **the two reds reproduced** (`FF`, both anchored `FAILED`);
* restored the fixed file, `diff -q` silent against the kept copy and
  `sha256sum` `5a6c4210…` on both.

## The green run

`tests/rules/test_perception_entity_key_rung.py` +
`tests/rules/test_perception_identity_linger.py`: **33 collected (20 + 13), 33
passed, 0 anchored `FAILED`, 0 xfail, 0 xpass.**

## The xfail flipped to a plain test, and a finding about it

`test_a_stranger_may_not_wear_his_key_by_resurrecting_his_dead_track` was
`@pytest.mark.xfail(strict=True)` naming brief 159 in its reason. The marker is
gone and the test is a plain passing test. **But it would NOT have XPASSed on
this fix, and that is worth recording**: its body asserted the *pre-fix*
inheritance (`arm[0].track_id == his_tid`, `arm[0].pid == his_pid`,
`carried_identity == "Ryan"`) before reaching the `!=` assertion the xfail was
named for. With the guard landed those earlier lines fail, so the test would
have gone on reporting **XFAIL** — passing, silently, for a new reason — and
nobody would have learnt the fix had landed. A strict xfail is a tripwire only
for the assertion it fails on; it was not one for this landing. The arms were
rewritten to the post-fix expectation rather than merely unmarked.

## Tests added, all in `tests/rules/test_perception_entity_key_rung.py`

Built by **calling the writer** throughout — task 36 H's `_rig`/`_run` rig
imported, not copied; nothing sets `status`, `label`, `was_known_as` or `pid`
by hand; the demotion is driven by feeding a drifting embedding until the real
clause lets go. Expected values are spelled out literally, never computed by
the code under test. `is not None` / `in` rather than truthiness.

* `_dead_uncertain()` — the writer-driven fixture: recognised, hand up, leaves.
* `_in_view_keys()` — reads `PeopleModel.snapshot()['in_view']`, because a
  REFUSED resurrection legitimately leaves two roster entities (the retired one
  out of view and the fresh track in it) and `_roster_row` asserts exactly one.
* `test_a_stranger_may_not_wear_his_key_by_resurrecting_his_dead_track` — arms
  A and B, control first so a guard broken for `known` too is a louder event.
* `test_the_same_face_returning_inside_the_window_still_resurrects_his_track` —
  arm C, **the acceptance criterion**.
* `test_his_own_return_with_a_changed_face_costs_two_seconds_and_not_his_pid` —
  arm C2, the cost pinned so it cannot drift silently.
* `test_a_dead_track_with_no_carried_identity_is_untouched_by_this_guard` — arm
  D, both halves, the cosine-0.0 one being the untidy one that actually asserts
  the change's scope.
* `test_the_carried_identity_cannot_have_expired_where_this_guard_runs` — arm
  E, plus the live/dead asymmetry driven on a live track.

## `identity_let_go` and `key_demoted_from_id`

Unchanged, and that is the expected reading rather than a null result: both
counters are written on the **demotion** path in `people.py`, which this change
does not touch — 159 acts at Phase 2 resurrection, after the demotion has
already happened. Read with `json_each`, never `json_extract`: the key is
literally `persons.tracker`, with a dot inside it, so
`json_extract(json,'$.stage_counters.persons.tracker.identity_let_go')` parses
as nested objects and returns NULL for ever.

## The perception replays, read against their own log

`pytest -m replay` on gx10-1 (the recordings live in `~/bench-archive/31` and
the gate skips elsewhere): **2 passed, 1 skipped, 8222 deselected**, run three
times — post-fix, pre-fix, and again on the restored shipped file, 18–21 s each.
The overlay went to the TOOL: the gate reads the `--with` flags out of
`deploy/perception.service`'s ExecStart and applies them to the
`perception-tick` subprocess; nothing was applied around pytest. A census of
ZERO other pytest processes was printed before each run.

Read against the report, not instead of it:

| | 34-c3-one-person | 34-c3-enter-dwell-leave |
|---|---|---|
| `summary.stage_counters.faces_feed.rebuilds` | **370** | **682** |
| `sequence_meta.frames_fresh` | **370** | **682** |
| equal? | **yes** | **yes** |
| `stages.faces.gallery.people` / `.vectors` | 0 / 0 | 0 / 0 |
| `persons.tracker.counters.identity_let_go` | 0 | 0 |
| checks | 4 pass, 6 cannot-assert, 1 not-exercised | 5 pass, 6 cannot-assert |
| wakes | 1 | 1 |

`rebuilds == frames_fresh` on both, so the detector ran on every fresh frame.
Two near-misses worth naming, because reading either would have produced a
confident wrong number: `stages.feed.counters.rebuilds` is **0** and is a
DIFFERENT counter (the gaze feed's), and `summary.frames_fresh` is **0**
because it is a last-tick reading and not a total. The pair that answers the
question is `summary.stage_counters.faces_feed.rebuilds` against
`sequence_meta.frames_fresh`. And `stage_counters` is walked, never
`json_extract`-ed: the tracker's key is literally `persons.tracker`, one key
with a dot inside it, and indexing it as two levels raised `KeyError:
'tracker'` here — the documented trap, caught by an error rather than by a
silent `None`.

stderr: the gate's own `_stderr_verdict` asserts **826 bytes, sha16
`763a40a4588f6103`** against the known-healthy string and passed on every run,
so stderr was byte-for-byte the healthy baseline. Exit code 0 (not 1, a rule
failure; not 2, the overlay guard; not 139). `journalctl -k` NVRM lines this
boot: **1 before and 1 after all three runs**, so no replay-arm re-run rule was
engaged and none was needed.

### AND THEY ARE STRUCTURALLY BLIND TO THIS CHANGE. Said plainly.

A green replay here does **not** imply coverage of 159, for the same reason it
did not on the rung fix, and the reason is in the report: `gallery.people: 0`,
`vectors: 0`, reason *"no enrolled faces"*. With an empty gallery no detection
is ever matched, so no track is ever `known`, so `was_known_as` is never set,
so **`carried_identity(now)` is None for every track on every tick** — and the
changed branch is never entered. The branch it replaced (`dead.status ==
STATUS_KNOWN`) was never entered either, for the same reason: **on these
recordings the old predicate and the new one are identically False on every
tick**, which is a stronger blindness statement than the rung's and is why the
reports should agree.

Measured rather than asserted, pre-fix against post-fix on the same two
recordings, comparing the reports with wall-clock and timing fields dropped:
2,920 and 2,044 differing leaves, and **every one is accounted for** —
2,905 / 2,031 are per-run random 6-hex `track_id`/`pid` values (and the roster
keys and wake kinds built from them), plus the pytest tmp path, plus
`summary.from`/`to`. The one quantity that is neither,
`faces_feed.bytes_last` 302→303 and 74→75, was chased rather than written off:
the derived `faces-replay.json` documents differ **only** in `track_id`, `pid`
and `ts` (`1791888888.04` against `1791888983.027`, one character of JSON float
repr), with bbox, landmarks, `status: unknown_stable` and `label: null`
byte-identical. So the detector produced the same geometry and the same
identity-free verdict on both sides of the change.

What the replays therefore DO establish: the resurrection path is exercised
(`enter-dwell-leave` reports births 3, deaths 2, graveyard 2) and shows **no
regression on the only rung it can reach, which is arm D's** — a dead track
with no carried identity, resurrected on overlap alone, exactly as before. The
unit tests are what exercise arms A, B, C, C2 and E.

## `make lint`

**Exit 0.** `ruff check .` all checks passed; `tools/shadow_lint.py` 571 files
clean from `git ls-files` (tracked only). It earned its place on the first run
by going red: removing the file's only `@pytest.mark.xfail` left `import
pytest` unused (F401, the sole `pytest` reference in 1,389 lines), which is a
real consequence of flipping the marker that neither the targeted tests nor the
replays could see. Import removed, re-linted green.

## Gates, counts and instruments

* **`.pth` sha256 (first 16), read before and after every gate and unchanged
  throughout**: `ecf7a632328ca39b` body, `74a52cf07e20ad19` brain,
  `30109e33ee9b1501` mind, `52d413a589a5e3b7` perception — all four equal to
  the brief's expected values at every read.
* **All four `__file__` inside the worktree** before every verdict, asserted
  inside the probe script with the root taken from the `WT` shell variable (not
  a literal written twice), for `body`, `brain`, `mind` and `perception`. No
  `python -I` or `-E` anywhere: `-I` implies `-E`, which drops `PYTHONPATH`.
* Targeted green on the shipped tree: `test_perception_entity_key_rung.py` 20 +
  `test_perception_identity_linger.py` 13 + `test_perception_tracker.py` 53 +
  `tests/rules/test_row_keys.py` 304 = **390 collected, 0 anchored `FAILED`**.
  `test_row_keys.py` was run by its real path (`tests/rules/test_row_keys.py`)
  because a bare `tests/test_row_keys.py` is "file or directory not found" — a
  zero from a path that does not exist. No row key was added, so the two
  `row_keys.py` duplicates needed no edit.
* Wider run, `tests/rules/` + `tests/contract/`, `-m "not replay"`:
  **6,449 passed, 19 skipped, 0 failed, 0 error, exit 0.**
* `make test`, `make test-orders` and `make test-clock` were NOT run — the
  orchestrating session takes those in an engine-stopped window.
* `git status --porcelain`: the worktree carries exactly
  `M perception/src/perception/track.py`,
  `M tests/rules/test_perception_entity_key_rung.py` and this untracked results
  file. **`/home/ryan/Repos/Hexapod` is 0 lines** — the live tree was never
  touched.

## Declined, and why

* **Did not commit, push or restart anything**, and did not stop or start any
  unit, container or process. The orchestrating session owns the commit and the
  four-gate receipt.
* **Did not touch the association scoring.** `ASSIGN_ALPHA_IOU`,
  `ASSIGN_BETA_EMBEDDING` and `ASSIGN_COMBINED_THRESHOLD` are unchanged; the
  brief's second stop condition names that as out of scope and the fix did not
  need it.
* **Did not take the gallery-match lever** that would remove arm C2's 2 s, even
  though `det.match.label` is available at the site. It reaches the gallery
  into Phase 2, is a different change, and is recorded above rather than built.
* **Did not touch `entity_key`'s rung**, the absorption path, `occupancy`,
  `brain/social/moment.py`'s migration follower, `room.py`'s roster redirect or
  the ledger's inverted migration direction — all named out of scope.
* Removed one directory my own run created, `bench/08/live/20261013T104831Z/`
  (two files, 2.1 kB): `tests/conftest.py`'s `live_out_dir` fixture writes one
  per pytest run, and this one came from my `tests/contract/` run rather than
  from anything 159 needs. Count asserted equal to the plan (2 files, 1 dir)
  and no process holding it as cwd, both read in the same call as the `rm`,
  each file named literally rather than globbed.
* No `sudo`, no docker, no `git stash`, no `pkill`, no Pi access, no store
  access, no env-file reads.

## A correction of my own

My first arm E fixture built the live-track half with 5 s of occlusion and
asserted the track was `uncertain`; it read `known` and the test went red. The
cause is the one the file's own helper already encodes: at five seconds the
10 s vote window still holds 50 % named votes, which is exactly
`LABEL_AGREEMENT_HOLD` (0.50), so the hysteresis hold keeps a LIVE track
`known`. (`_dead_uncertain` reaches `uncertain` on five seconds only because
the empty-room seconds that kill the track prune the named votes out of the
window first.) Fixed by using `_known_then_occluded()`, this file's existing
writer-driven helper, with the reason written beside it so the 20 s is not
"tidied" back down. Found by the test, not by reading — which is the point of
driving the fixture.
