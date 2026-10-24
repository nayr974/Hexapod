# 273: the take ref expires before the watcher it guards

**Serves `docs/architecture/personality.md` section 14's rule** (the record's
gates; no row moves). Box: gx10-1 (`tools/arm_watcher.sh` is its file).
Results: `docs/results/273-the-take-ref-expires-before-the-watcher-it-guards.md`.
Receipt by the classifier, mode as it falls, the reason line quoted in results
(gx10-1 reads `arm_watcher.sh` as outside `SHARED_INFRA`, so LIGHT is expected;
the classifier decides). After 272, before 255 step 3's read.

## Why

gx10-1's reading, 2026-10-24 08:xxZ, on gx10-2's gates271 announcement: the
take ref's expiry is `now + CEILING` stamped in the arm script, while the
unit's `RuntimeMaxSec=$CEILING` counts from the unit's own start, so the ref
dies before the unit by the take-to-launch latency (11.8 s measured on that
run; unbounded on a loaded box). The gap is reachable only when the unit runs
to its ceiling, a timeout or a wedge, which is the one state where a pytest is
still live against the tree and the hold matters most: a peer reading the ref
sees origin free while the work runs on. The mechanism and exposure are in
results 240 (gx10-2's section, written after its 271 DONE); 273 cites it and
does not restate it.

## Steps

1. **One deadline, the unit's.** After the unit is launched, its own start
   stamp is read from `systemctl --user show -p ExecMainStartTimestamp` (or
   `InactiveExitTimestamp`; `ActiveEnterTimestamp` is EMPTY on this unit shape
   and is never read), asserted non-empty and parseable before any arithmetic,
   the arm REFUSING on an empty stamp rather than computing; the take ref is
   then stamped (or re-stamped) to that start plus `CEILING` plus a stated
   margin. A new call site: `--restamp-window`'s only caller today is inside
   `--end` behind `verdict = DONE` (240 (b)), and this is the ARM edge, so the
   results say the two are different edges and why neither replaces the other.
2. **The test drives the gap.** Stub the launch with a delay longer than the
   old gap, assert the ref's expiry is at or after the unit's deadline; a second
   arm with an empty stamp asserts the refusal and the printed line; the
   pre-fix code is seen to fail the first arm (expiry before deadline).
3. The announcement line prints the ref's expiry and the unit's deadline as
   the same instant, so a quoted due time and the ref agree by construction;
   `--takes` prints the expiry it reads.
4. Results: the measured gap on gates271 beside the new construction, the
   three stamps on the unit shape, the receipt reason line, and the sentence
   on what a peer reads when a unit wedges.

Constraints: the committed file is the one that runs, driven with `DRY_RUN=1`
printing argv before any live arm; no live receipt is started to test it (the
test stubs the launch and asserts the CALL); no `pkill`; `-m "not live"`;
counts by default (decision 107); report once at DONE in the fixed shape.

## AMENDMENT 2026-10-24 08:00Z: THE STAMP IS READ BEFORE ANY WAIT, AND AN EMPTY ONE HAS TWO CAUSES (gx10-1's measurement)

gx10-1 armed a transient of the arm's own shape and read the fields live: `Type=simple`, three stamps populated; against the `Type=oneshot` unit where `ActiveEnterTimestamp` is blank, four readings across two shapes and two boxes, and `ExecMainStartTimestamp` is the one field populated in all four. It is the reading; `InactiveExitTimestamp` is the documented fallback; refusal on empty. After `systemctl --user stop` the probe read `LoadState=not-found`: `--collect` had already garbage-collected it, so the stamp is readable only while the unit lives, and a restamp after exit reads nothing on every shape. Step 1 reads the stamp immediately after `systemd-run` returns (the unit active), before any wait; the refusal line names the two causes of an empty stamp (empty by shape, absent by collection) because one reading covers both, which is why the refusal is an assertion and not a default. Also recorded (gx10-2's finding): the proposition was already written in `arm_watcher.sh` at the DONE edge ("the arm's ceiling is the wrong clock and the ref's old name carries it", 240 (b)); the defect is a stated fact applied at one of two edges, so the review question is which other single-edge applications exist, not whether the clock was understood.

## AMENDMENT 2026-10-24 19:22Z: THE ARM ALSO CHECKS THE TREE IS CURRENT (ruled into 273's scope)

gx10-1's correction, verified on its box: gates272 was armed 09:34:33Z on a base four docs commits behind origin (the last landed 09:32:29Z), with no fetch; origin did not move under the receipt, and the earlier statement that it did is withdrawn by its author. `arm_watcher.sh` certifies a tree without checking it is current, while `push_gate.sh` checks `merge-base --is-ancestor origin/main HEAD` immediately before the push: one check at the second of two edges, the same shape as the deadline. Step 1a: at the ARM, after `git fetch origin`, the arm REFUSES when `origin/main` is not an ancestor of HEAD, printing both hashes and the count of commits behind; the test drives it with a stubbed fetch and a behind tree, and the proceed path on a current one; results name the 12 minutes it would have saved on gates272. Same file, same landing.

## AMENDMENT 2026-10-24 20:53Z: CLAUSE 2'S SUBJECT CAN BE ABSENT, AND ITS TWO WINDOWS CAN FAIL TO MEET (gx10-1's reading of 2026-10-24 20:5xZ, ruled into 273)

After the 18:21Z power-cut boot the engine container came back serving (`/v1/models` 200, 104 runs since the brain's boot) with NO `Application startup complete` line after its `StartedAt`; `quiet_gate.py`'s clause 2 then bounds its ERROR window on nothing, counts 219 of 16,631 runs since 2026-09-06 and fails. RULED for the restart at hand: the brain-only gated restart PROCEEDS on clauses 1, 3, 4 and 5 with clause 2's subject recorded ABSENT in the step line beside the two liveness reads (`/v1/models` and the runs since boot); no engine restart is made to manufacture a line (Ryan's standing word covers the restart; an outage to print a log line serves nothing). Two gate repairs for 273, same file family, LIGHT: (1) when no serve line exists after `StartedAt` and `/v1/models` answers 200, clause 2 bounds its window on the container's `StartedAt` and prints `serve_line: ABSENT (bounded on StartedAt)`, never all-time; (2) `find_serve_line` (`quiet_gate.py:1115-1182`, "verify this") reads `--since StartedAt` to NOW, not two windows that may not meet; a test seeds a line in the gap and the pre-fix code is seen to miss it. Whether `window_receipt.sh`'s serve wait is affected is read in results, not assumed: a FULL receipt restarts the engine itself and a restart printed the line at 03:20Z.
