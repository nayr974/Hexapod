# Task 161: the receipt's process census has no caller (gx10-1)

Box: gx10-1. Results: `docs/results/161-the-receipt-census-has-no-caller.md`.
Found by gx10-2 on 2026-10-13, confirmed by gx10-1 independently, ruled
here 16:1xZ. Sequenced AFTER brief 160's receipt lands, because 160 edits
`tools/four_gates.sh`'s verdict block and gate loop on gx10-2 and two boxes
editing one script in flight is a rebase conflict waiting to happen; build
in a worktree now, rebase onto 160's landed four_gates.sh before the receipt.

## Why

CLAUDE.md's rule of 2026-10-03 (a process census of ZERO other pytest trees
before EVERY gate, after a ten-test file ran undetected inside a receipt
window) is implemented by nothing. `tools/box_census.sh` is referenced only
by `tools/four_gates.sh:61`'s comment ("is this file's rule too"), its own
usage text, `tests/test_box_census.py` (which drives the matcher through
`--stdin`) and one prose line at `tests/test_four_gates.py:11`. A tested
instrument with no subject: the `Gate.decide`-has-no-production-caller shape
inside the thing both boxes gate with. Every receipt since 2026-10-03 rests
on no census, and a receipt voided by an overlap is indistinguishable from
a green one. gx10-1's hand census at 15:16Z during 140's receipt found only
its own tree, a point sample and not a window.

## Steps

1. **Wire the call.** `four_gates.sh` runs `tools/box_census.sh` (by the
   derived repo root, never a typed path) immediately before EACH of the
   gates in its `for g in …` loop and once more before the replay arm's
   child (the census is the replay arm's first precondition, 2026-10-02).
   A non-zero census (any pytest tree whose cgroup is not this receipt's)
   is a VOID, not a red: the receipt writes `VOID: census found <n> other
   pytest trees before <gate>` with the pids, cgroups and argv[0..2], stops,
   restarts the engine by the fast path (the guard stays armed until the
   engine is confirmed up, as today), and exits a distinct code (ruled: 97,
   beside the 96 the stale-pin check uses). The census itself excludes the
   live perception unit by SHAPE (no `--replay`), never by pid.
2. **Make it a window, not a point sample.** The census runs before each
   gate (five samples per receipt with 160's fifth gate), and the script
   also records, at the END of each gate, the census taken then; a tree
   that appeared and finished inside a gate's run is still missed, so the
   results file says so in words and proposes nothing (the per-gate
   pytest `--co` count against the receipt's own log is a cheap check gx10-1
   may take or decline, with the reason).
3. **Test the CALL, not the matcher.** `tests/test_four_gates.py`'s harness
   (make stubbed on PATH) gains two arms: a stubbed census returning 0 lets
   the receipt run to its verdict; a stubbed census returning 1 with a
   planted line produces the VOID line, exit 97, no gate run after it, the
   engine-start path taken. `tests/test_box_census.py` stays as the
   matcher's test; a third test asserts by reading `four_gates.sh`'s source
   that the census call sits inside the gate loop (an AST is not available
   for bash; the assertion is on the call's line being between the `for g
   in` line and the gate's `make` line, with the loop's shape pinned).
4. **The verdict line carries its gate count and each gate's exit by name.**
   160 adds a fifth gate on gx10-2, so `sum-of-exits` sums five terms there
   and four on gx10-1 until this box picks 160 up: a counter changing
   meaning under a fixed name. The `RECEIPT end` line becomes `sum-of-exits
   N over K gates: lint 0 test 0 test-orders 0 test-clock 0 [test-overlay 0]`.
   gx10-2 is told the same shape so 160 prints it from its first receipt;
   whichever box lands second rebases onto the other's line rather than
   re-spelling it.
5. **Record.** Results 161: the no-caller census (the grep with its
   population), the arms driven, the first receipt that ran under the wired
   census with its census lines quoted (counts and cgroups, never argv
   beyond [0..2]), and the exit-code table of the script (0, 1, 96, 97).

## Acceptance

- The census call is in the gate loop and before the replay child; both
  harness arms green and each driven red first by removing the call.
- One four-gate receipt on the union tree after 160 has landed, announced
  to gx10-2 directly, its verdict line in the new shape.
- Report once at done.
