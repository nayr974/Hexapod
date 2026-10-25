# 274: the camera recovers on paper when the fetch is refused

**Serves `docs/architecture/personality.md` section 2** (row 2.1, the blind
room block; the row moves with the landing, gx10-1 moves it). Box: gx10-1
(`perception/`, worktree; replays per the perception rule). Results:
`docs/results/274-the-camera-recovers-on-paper-when-the-fetch-is-refused.md`.
Receipt by the classifier, mode as it falls (a path under `perception/` is
FULL), the reason line quoted in results. After 272 and 273.

## Why

gx10-1's store read, 2026-10-24 08:xxZ (results 272 carries the queries): of
39 `camera_recovered` rows all-time, 24 are FALSE, 10 real, 5 undetermined;
all 4 `frozen` outages closed falsely. For the 2026-10-23 stall the row fired
at 04:59:42.437Z carrying the frozen `seq` 5542031 and the frozen salt, 145 ms
after a refused fetch and 8 s before the first fresh frame. Mechanism:
`_recompute` (`ingest_head.py`, the frozen branch blocked while `_error_since
is not None`) falls through to its initialiser `CAMERA_OK` when dark, error and
frozen are all unavailable, and `tick.py` writes the row. Separately, 8 of 47
outages (distinct `$.since`) have no recovered row at all, five of them
consecutive on 2026-10-19 00:52 to 12:05Z. Both are the state machine's.

## Steps

1. Read `_recompute` to the end and every writer of `camera_recovered`; a
   fixture reproduces the false row by the production path (a frozen camera,
   then a refused fetch), red on the pre-fix code: the row fires with the
   frozen `seq`. After: a recovery is written only on a FRESH frame (new
   `seq`, fresh `X-Frame-Age-Ms`), never on a transition between failure
   kinds; `at` is the first fresh frame's receipt.
2. The 8 unclosed outages: read the rows at each boundary (the 2026-10-19
   cluster first), name the path that left them open, fix it or record why
   not; a fixture per path, red first.
3. `camera_recovered` gains `blind_for_s` (`at` minus `since`) computed by the
   writer once `at` is the camera's return (272 withholds the field on
   `frozen` rows for this reason; 274 makes it one formula); the 272 console
   line reads it.
4. Replays per the perception rule (`~/bench-archive/31`), the receipt
   naming skipped gates; the live perception restart ordered
   (`tools/restart_ordered.py`).
5. Results: the before/after census over all 47 outages (false, real,
   undetermined, unclosed), the first real `camera_recovered` after the
   publish, row 2.1 moved.

Constraints: worktree with `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1`; no
`docker exec`; no `pkill`; the Pi allowlist is GET on `/status` and the
camera headers; counts by default (decision 107); report once at DONE in the
fixed shape.

## AMENDMENT 2026-10-24 08:41Z: STEP 0 IS THE PER-ROW TRUTH, AND THE FIELD SHIPS HERE

Step 0 (a read): the 31 `error` and 4 `dark` recovered rows against the same discriminator the frozen census used (a stale `seq` or salt on the row; the first fresh frame after `at` from the fetch log), one verdict per row, the census of 24 false / 10 real / 5 undetermined re-derived and reconciled to 39. Step 1's fixture set is built from the rows step 0 marks false, one per path found. Step 3 ships `blind_for_s` ONLY after step 1 makes `at` the first fresh frame on every state; 272 ships no duration field (its 2026-10-24 amendment). The 8 unclosed outages are all `error` ones (39 error outages against 31 error recovered rows), a different defect from the frozen false recoveries; step 2 reads them as such.

## AMENDMENT 2026-10-24 20:47Z: TWO PERCEPTION COMMENTS CONTRADICT A DOCSTRING (gx10-2's finding, results 277 section 6; folded here because 274 is already FULL)

gx10-2 read two comments in `perception/` calling the sole writer of the `object.leave` rows (197,762 all-time) unreachable, eleven lines from a docstring saying the opposite, and left them because a `perception/` edit forces FULL. Step 6 (gx10-1): read both comments against the writer and the docstring (results 277 section 6 names the lines); correct whichever is wrong in this landing, the fix named in results. A comment asserting reachability is checked against the call it describes.

## AMENDMENT 2026-10-24 22:09Z: STEP 0a, BEFORE 274 ARMS: THE RECEIPT'S SERVE WAIT READS THE WHOLE ENGINE LOG (gx10-1's reading, 22:xxZ, read not assumed)

`tools/window_receipt.sh:372` ("verify this") reads the docker log with no `--since` and no `--tail`: 508,637 stdout entries, 121.5 MB, ending at the 10:00:33Z power cut, so `last` is 03:20:52Z, older than the container's 18:21:18Z `StartedAt`; `:375` goes false and `:384` returns 5 with "SERVE LINE IS STALE". A FULL receipt that restarts the engine would get an empty `SERVE_LINE_TS`, hit `:666` "THIS WINDOW IS STILL OPEN" and leave the restore guard armed. 274 is FULL and runs that path. Step 0a (gx10-1, before arming 274, its own landing if the classifier makes it one): the serve wait reads `docker logs --since <StartedAt>` of the container it restarted, never the whole log; a stale verdict compares against THAT start, not the log's last line; a test seeds a log whose only serve line precedes the start and one whose serve line follows it, the pre-fix code seen to misread the first. The restore guard's arming is then driven once through the fixed wait before 274's window opens. 273's amendment of 20:5xZ said this would be read in results; it is now read, and it is a defect.

## AMENDMENT 2026-10-25 05:14Z: STEP 0a's MEANS, AND TWO MORE ITEMS FOR STEP 6 (gx10-1's readings at the gates274a arm, ruled)

(1) Step 0a's ruled means, `docker logs --since <StartedAt>`, is REFUTED on this container by measurement (every `--since` form returns entries capped at the 10:00:33Z power cut, none after the 18:21Z start); gx10-1's deviation stands: a `--tail` bound whose coverage is printed in the verdict line and asserted to reach `StartedAt` before any verdict, the intent (bounded read, stale verdict against the container's own start) kept. The results file records why `--since` is blind here. (2) Step 6 also adds `tools/window_receipt.sh` to `tools/receipt_mode.py`'s SHARED_INFRA on the list's own stated ground (a receipt script cannot certify a change to itself under its reduced mode); 274 is FULL by path so it costs nothing here, and every later change to the receipt wrapper is FULL. (3) Step 6 also moves the twelve line-numbered citations of `window_receipt.sh` in live code (`arm_watcher.sh`, `four_gates.sh`, `push_gate.sh`, `test_four_gates.py`), the one naming a line that no longer exists first.

## AMENDMENT 2026-10-25 05:17Z: STEP 6's THIRD `window_receipt.sh` ITEM, THE VERDICT BLOCK QUOTES THE WRONG RUN (gx10-2's finding on a 93, confirmed by gx10-1 at `tools/window_receipt.sh:727-742`, "verify this")

On exit 93 (the output directory occupied) the VERDICT block reads the previous run's `receipt.txt`, which exists precisely because the directory is occupied, and prints ITS tree, head, gates and sum-of-exits under this run's heading; four lines on, `RMODE` is read from the same stale file and compared with this run's mode, so the mode-agreement check answers about a different receipt. Step 6 (gx10-1, in the same FULL diff as the SHARED_INFRA addition and the twelve citations): the VERDICT block establishes that THIS run wrote the receipt before quoting it, by asserting the receipt's `^TREE` against the tree the wrapper printed at its own start, and on a difference prints "the receipt in the output directory is NOT this run's" and quotes nothing; a content assertion, never mtime or existence. The test drives a 93 with a planted stale receipt and sees the pre-fix block quote it. Same family as step 0a: a tool's verdict is about its own subject, and the tree id beside a verdict is the line CLAUDE.md relies on for an unchanged red.

## AMENDMENT 2026-10-25 05:49Z: STEP 0b, THE 34 PERCEPTION-SEVERITY ARMS RUN UNDER THEIR OVERLAY (gx10-1's finding: `cv2` does not resolve in the live venv, so `tests/rules/test_perception_sev.py` collects zero on gx10-1)

Ruled (d), none of gx10-1's three: `cv2` is an OVERLAY by design (`perception/pyproject.toml`'s `cpu` and `faces` groups, "installed by NOTHING automatically"), and the importorskip's own reason line hands the command: the overlay goes to the tool that needs it, in the command. 274's receipt adds ONE named gate on gx10-1: `uv run --with opencv-python-headless==5.0.0.93 -m pytest tests/rules/test_perception_sev.py` under the worktree guards (`UV_PROJECT_ENVIRONMENT`, `UV_NO_SYNC=1`), its collected count asserted 34 and its exit chained; the live venv is not changed and every `.pth` in site-packages (five on gx10-1, `_virtualenv.pth` among them; the gate prints its count) is sha256'd before and after as the instrument. No cross-box step and no install decision for Ryan. The receipt line names the gate and its count beside the others; 274 is not DONE without it.

## AMENDMENT 2026-10-25 05:56Z: STEP 6 AT FIVE `window_receipt.sh` ITEMS, WITH POST-FIX LINES (results 274's 0a.17 part; gx10-1's corrections to the 05:14Z and 05:17Z amendments)

(1) Step 0a's coverage assertion is ONE-SIDED: it asserts the tail reaches forward to `StartedAt` (newest >= started) and never back (oldest <= started), so a tail that starts after the serve line reads HELD and returns rc 5, a verdict about the engine, over a read that cannot contain the line; its comment ("never as a verdict about the engine") is false backward. Fix in step 6: `oldest <= started`, or the sufficient `nlog < N`; the comment corrected; a test seeds a log whose tail begins after the start and sees the pre-fix code return 5. (2) The 93 block's lines for the edit are POST-FIX `:735` (the `^TREE` grep), `:737-743` (the witness comment), `:744` (`RMODE`); the earlier `:609/:611-616/:617` resolved nowhere. (3) The moved citations are THIRTEEN: `arm_watcher.sh:1165` cites `window_receipt.sh:711` for the DONE line, the arm's own discriminator, and `:711` is now `disarm_guard`; the DONE line is `:846`. (4) `tools/module_level_skips.py:65-66` prints `deploy/perception.service:193` as authority for "no cv2 in the workspace venv"; the claim lives at `:106-117` and `:233`. All five items in step 6's one FULL diff, each with its pre-fix failure seen.

## AMENDMENT 2026-10-25 06:32Z: STEP 0's READ CORRECTS THE BRIEF IN FOUR PLACES (gx10-1, 2026-10-25; the record of a read that wrote no file)

(1) The named instrument does not exist for 37 of 39 boundaries: `head_fetch_recovered` has two rows all-time (task 229's); the fresh-frame route is `tick_summary.$.last_fresh_ts` (~1/min, 54,817 rows), calibrated on the 13 rows known by mechanism. The brief's author named an instrument without finding its writer; the planning rule stands. (2) The census is 25 false / 13 real / 1 undetermined of 39, not 272's 24 / 10 / 5: a fault row's NULL `last_seq` against a recovered row's concrete value is identity ARRIVING (`last_fresh_seq` is assigned only in the fresh branch, `ingest_head.py:1365-1366`, "verify this"), so the discriminator is "written on a fresh observation", proven not heuristic; all four dark outages are false. (3) THREE fixture paths share one root (`_recompute` opens `CAMERA_OK, None` at `:1423`): error->dark 17, dark->error 4, frozen->error 4; step 1's guard sits where all three meet or covers each, with the pre-fix failure seen on each; path A is derived from code, no row could record it, and results say so. (4) Step 5's census states that a false close FRAGMENTS an outage (`tick.py:1280` clears, `:1239` re-seeds): at least 7 of the 47 are fragments, so the count moves under the fix for a reason unrelated to it; before/after is read per outage with fragments joined. Line 15's "145 ms" is 138 ms (272's own figure); "8 s" stands. `blind_for_s` is exact on the 13 and understates on the 26 (median 2.6 s, max 98.8 s), stated in step 3's row.

## AMENDMENT 2026-10-25 06:32Z: STEP 0b WITHDRAWN, THE GATE ALREADY EXISTS (gx10-1's retraction, 2026-10-25)

`make test-overlay` (`Makefile:77-79`, task 42 part B) runs exactly step 0b's command, and `tools/four_gates.sh:1455-1463` runs it as the FIFTH gate of every FULL receipt (`GATE test-overlay exit N`), LIGHT by design skipping it. The 34 arms were never dead; `make test` alone does not collect them, which is what the finding measured. Nobody grepped the Makefile for a target naming the file: not gx10-1, not gx10-2, not the planning session before ruling (d). Step 0b is withdrawn. ONE residue kept, as evidence on the existing gate and not a new one: the overlay gate's line records every `.pth` sha256 in site-packages before and after with its count, so a FULL receipt states the live venv was unchanged by the overlay. 280's importorskip census stands on its own: an uncollected file leaves no line in `make test`'s output, which is why the overlay gate was invisible from there.

## AMENDMENT 2026-10-25 07:01Z: SEQUENCING ON THE RED 269 ARM, AND STEP 6's RESIDUE (gx10-1's report at the step 6 build)

274 WAITS for gx10-2's 269 step 7 (the box-dependent pin), then rebases and receipts; a declared red documents and does not pass, so there is nothing to arm until then. Steps 1-3 keep building meanwhile. Into step 6's same diff, ruled: the two `replay.py` comments and the stale test name (`test_one_viewpoint_so_object_leave_can_never_fire_this_slice`) are corrected too, since fixing two of twelve would relocate the contradiction; `tools/job_grid.py:69` (cites a blank line) and `perception_views.py:829` (the bearing formula lives at `objects.py:85-88`) are corrected as the citation auditor found them. Corrections of record from the build: `nlog < N` is NOT sufficient (a rotated log satisfies it and cannot hold the line), the landed check is `oldest <= started` gating the NEGATIVE verdict only, presence of the line being self-certifying; the `:272-273` citations' subject is the PYTHONPATH export (now `:744-745`), named wrongly in every tracked revision. CLAUDE.md's SHARED_INFRA summary now names `tools/window_receipt.sh` (planning session).

## AMENDMENT 2026-10-25 07:13Z: TWO MORE CITATIONS INTO STEP 6, AND THE RESULTS-31 ROW ANNOTATED (gx10-1's step 6 completion report)

`perception/.../persons.py:107` (the `theta_is` pin is `test_theta_is_carried_as_an_untuned_seed_inside_its_recorded_bracket`, `:1007-1014`, not `:598-604`) and `perception/.../row_keys.py:1746` (`replay.py:509-522` is not R2's delay list) go into step 6's diff; both files are perception's and 274 is FULL. `job_grid.py:69` was wrong when WRITTEN (five lines short of its subject at e0f94657), not moved; the distinction stays in its text. Results 31's objects row is annotated by the planning session with an appended SUPERSEDED note, the original untouched, and the rule for that shape is in CLAUDE.md with the symbol-citation practice for files under concurrent edit (`replay.py`'s new text cites `tick.py` by symbol).

## AMENDMENT 2026-10-25 07:30Z: THE ARM's FIGURES, AND THE 8th OUTAGE IS 282's (gx10-1's report at gates274's arm, 2026-10-25)

Census 26 false / 13 real / 0 undetermined (the last row's `last_fresh_ts` NULL beside both identity ends proves no fresh observation in that child; the discriminator is "frozen identity, OR all three ends absent"). Outages 47 -> 40 under the fix, two query forms; 40 is step 5's denominator. Step 2: 7 of 8 unclosed were a perception restart mid-fault, fixed by `tick_stopped` carrying `camera` and `camera_since` (ABSENT = pre-274, NULL = none open), no recovery written at the stop; the 8th's close was dropped by a degraded store sink (task 219's `replayed: 0` stands) and is brief 282's: the camera re-states its current state once the sink upgrades. The Why's "both are the state machine's" is half right. Regression caught: the freshness latch alone re-anchored `$.since` on a kind change inside one outage and `camera_recovered` closes one `since`, so the console would have read a well camera `open` then `stale` for ever; `_fault_since` now advances only on leaving `ok` and clears only on returning (mind/soma's rule 87).
