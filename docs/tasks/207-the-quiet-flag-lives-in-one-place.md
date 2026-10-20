# Task 207: the quiet flag lives in one place (gx10-2, after 206, before 199)

Box: gx10-2 (`pyproject.toml`, `Makefile`, `tools/pytest_clock_shift.py`,
`tools/test_orders.py`, `tools/four_gates.sh`, `tools/push_gate.sh`, the nightly's
reader, one test). Results: `docs/results/207-the-quiet-flag-lives-in-one-place.md`.
Author: the planning session, 2026-10-16. **Serves: none** (test infrastructure; no
behaviour of the robot).

## Why (three instruments blinded in three sessions in one day)

`pyproject.toml:55` carries `-q` in `addopts`, so any caller adding its own `-q`
runs at `-qq`, which drops the summary count line and the collection list. On
2026-10-16 it blinded gx10-2's before/after collection count (both 0, reconciled
to a tidy +0), gx10-2's 205 arms, and gx10-1's `--collect-only -q` reading
`0 collected` over a file with 33 tests; on 2026-10-14 it had already produced a
reported reaped run over two complete, byte-identical logs. Every author knew the
rule. A repair that removes the chance to forget outranks a fourth statement of
it.

## Ruling (the planning session's)

`-q` comes OUT of `addopts` and goes INTO every caller that wants it, once, where
it can be read. A `conftest` guard refusing a doubled flag was considered and
rejected: it is the rule in code, still reachable, and it would make the gates
report a refusal where they used to report a count.

## Steps

1. `addopts` becomes `-p no:cacheprovider --import-mode=importlib`. Every pytest
   call in the `Makefile` (`test`, the replay invocation, `test-orders`,
   `test-clock`, the overlay call at `:57`) passes `-q` explicitly, so each
   gate's log keeps the shape it has today; `git diff` of one `make test` log's
   first and last twenty lines before and after is in the results.
2. The readers that PARSE pytest output are read for a reliance on the implicit
   flag: `tools/pytest_clock_shift.py`'s `check()` (collects ids from lines, per
   `Makefile:208`), `tools/test_orders.py` (per-order counts against a baseline
   collection), `tools/four_gates.sh`'s verdict and collection census,
   `tools/push_gate.sh`'s union test, the nightly's reader. Each either passes
   `-q` itself or is shown unchanged; the receipt is the proof.
3. One arm: a bare `pytest --collect-only -q tests/<one file>` prints that file's
   count, non-zero, and `pytest --collect-only -qq` prints nothing, so the two
   forms are shown to differ on this tree (the denominator beside the verdict).
   A second arm reads `addopts` by import of the parsed config and asserts no
   `-q` in it, so the flag cannot come back silently.
4. The two CLAUDE.md entries that describe the doubling (2026-10-14 and 2026-10-15)
   are left as history; results 207 names them as closed by this landing.

## Acceptance

Results 207 with step 1's diff, step 2's disposition per reader, the arms'
output, and the receipt in the classifier's mode (FULL expected: shared test
infrastructure). Report once at done; then 199.

DONE 2026-10-20 09:12Z (gx10-2, dc280494): gates207 red on three pins, none in the robot's code (results 207's 4.2 part); gates207b FULL green on the fixed tree 88efea27, 08:01:42Z to 09:09:31Z, 9,669 passed plus 14 skipped identical across the three orders, test-clock green at all three offsets, no rebase at the push (origin's tree id equals the receipted one). `-q` out of `addopts` and into the six Makefile sites and `tools/test_orders.py`; `test-clock` now says `-q -q` on purpose where it had the doubling by accident.
