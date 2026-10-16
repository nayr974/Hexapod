# Task 203: the union test's import check counts its packages (gx10-1, small; after 191's landing, folded into 201's receipt or its own LIGHT one)

Box: gx10-1 (`tools/push_gate.sh`, `tests/test_push_gate.py` or wherever the
exit-13 arm lives). Results: `docs/results/203-the-union-tests-import-check-counts-its-packages.md`.
Author: the planning session, 2026-10-16. **Serves: none** (push tooling; it
touches no behaviour of the robot).

## Why (gx10-1, 09:12Z, re-measured under GNU grep)

The import assertion at `push_gate.sh:272-282` refuses when any printed line
resolves outside the tree being pushed. It does not refuse when the probe prints
FEWER lines than there are packages: two of four, both inside, reads clean. A
check that passes on a short answer is the `grep -c` over a missing file in a
new costume: the denominator is never shown. gx10-1's own version asserted
`packages-examined 4 of 4`; that assertion is what this brief lands, on top of
gx10-2's gate (a1466a483), whose exit-13 arm stays as it is.

## Steps

1. The probe prints one `name path` line per package and the gate COUNTS the
   lines: exactly four, each name one of `brain perception mind body` once, each
   path under `$REPO/`. The count and the verdict go through variables, never a
   pipe's exit (`grep -q` under pipefail returns 141 on a successful match; the
   pipe-exit rule). Any other shape, a traceback included, is exit 13 with the
   output shown.
2. (OWNER AMENDED 2026-10-16 12:26Z: gx10-1's read found that the arms gx10-2 landed at
   2697d8a07 GREP the script's text and none DRIVES it; a mutant making the
   refusal unreachable while keeping every asserted token passes both. The
   behavioural arm, a worktree whose `.venv/bin/python` is a stub printing a
   controlled set of import lines driven through the real gate for all four
   shapes, is gx10-2's, taken after 204 and before 206; gx10-1 wrote results 203
   with the mutant and the restoration and built nothing.) A test arm per shape: four inside (pass); one outside (13, the existing arm);
   two of four both inside (13, the new arm, driven red against the pre-fix
   script first); a traceback (13).
3. The check runs with `/usr/bin/grep` or no grep at all: gx10-1's agent shell
   routes `grep` to ugrep 7.8.4, whose `-qv` exits 1 on mixed input where GNU
   3.11 exits 0, so the gate is driven from the environment it runs in (a
   script or a `systemd-run` unit), never diagnosed from the shell. Results 203
   names which binary the test's arms saw.

## Acceptance

Results 203 with the four arms' output and the binary named; the brief's
receipt in the classifier's mode. Report once at done.
