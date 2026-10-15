# Task 192: instruments that cannot be blinded at the keyboard (gx10-2, after 189)

Box: gx10-2 (`tools/`, tests); no publish. Results:
`docs/results/192-instruments-that-cannot-be-blinded-at-the-keyboard.md`.
Author: the planning session, 2026-10-15. **Serves `docs/architecture/personality.md`
sections 4.1 and 5.2** for steps 0 and 0a only (one predicate in the inner
life's budget reader; the drives reaching the mood row); the tools in steps 1-3
serve no section. Step 0a moves the 5.2 audit row's note at gx10-1's publish.

## Why

Two faults both boxes know as rules and still commit at the moment of
typing, three times each this week: a watcher armed with `> /dev/null 2>&1 &`
(gx10-1, gates188, the third instance in its own notes), and a before-and-after
reconciliation that measured the same tree twice and printed a clean zero
(gx10-2, 178). Both boxes agree the repair is not another rule: the blinding
form has to be unreachable.

## Steps

0. **`last_pass_at` gains the predicate `passes_this_hour` got in 186** (one
   keyword: rows with a `run_id`), because post-186 it answers with the newest
   row of any kind, a `capped` row included (gx10-2, 189, routed rather than
   touched because 186 left the siblings alone); a test seeds a pass then a
   refusal and asserts the pass's stamp; reverse-apply shows the refusal's.
   Receipted with this brief's run (no engine stop; gx10-1 publishes with its
   next restart and names it from the diff).
0a. **The mood row gets its drives** (ruled 2026-10-15 22:0xZ into this brief so it
   costs one receipt): `$.drives` has been an EMPTY OBJECT on all 3,103
   `mood_history` rows since 2026-09-06 while `$.v`, `$.a`, `$.label` and
   `$.bored` read 3,103 of 3,103 (gx10-1's census). The writer at `mood.py:1272`
   is right; the builder at `:1062` constructs `MoodInputs(...)` with no
   `drives=` argument, so `:1208-1209` never fills it: a declared field with no
   producer. The builder passes `state.mind.drives`' levels; the test drives
   the CALLER (the builder with its default config) and asserts a non-empty
   drives object on the row it writes, reverse-apply showing the empty one. Why
   now: 192 step 0's `last_pass_at` only matters if the quiet trigger can fire
   (0 of 167 rows so far), which turns on whether `restless` crosses
   QUIET_FLOOR 0.6, and without a drives series the question is unfalsifiable
   from the record; the fortieth day of drive history does not have to be lost.
1. **A watcher launcher**, `tools/arm_watcher.sh`: takes the command, a log
   path under `~/bench-archive/<task>/` and a ceiling; starts it as a transient
   `systemd-run --user` unit with its own cgroup, an absolute path and a
   working directory; captures stdout and stderr to the log BY CONSTRUCTION
   (no argument can send them elsewhere); writes `LOST MEASUREMENT` on the
   unit's death without a terminal line and `DONE` on one; prints the unit
   name, the log path and the first log line before returning. Driven once
   against a command that dies and once against one that completes.
2. **A reconciliation helper**, `tools/reconcile_collection.py`: given two
   refs, counts collected tests per file on each (without `-q`, the count
   shown non-zero), prints the per-file delta and the net, and REFUSES to
   report when the two trees' ids are equal or when a sanity path the caller
   names reads the same on both sides. Driven against two refs that differ
   and against the same ref twice (the refusal shown).
3. Both scripts carry their own tests; `window_receipt.sh` and the receipt
   wrappers on both boxes call the launcher by a named line (the wiring
   asserted on each box by its owner: gx10-1 for its wrapper, in its next
   receipt's step line).

## Acceptance

Results 192 with the two drives each, the refusal shown, and the wrapper
lines named. Report once at done.
