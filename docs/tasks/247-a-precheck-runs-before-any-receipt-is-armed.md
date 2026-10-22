# 247: a precheck runs before any receipt is armed

Box: **gx10-2** (`Makefile`, `tools/four_gates.sh`, `tools/window_receipt.sh`,
`tools/receipt_mode.py`). Author: the planning session, 2026-10-22, on Ryan's
order to cut token use ("Let's implement the top 5"). **Serves: none** (an operational tool that changes no behaviour of the robot's); section 14's rule read. Third person. Order on gx10-2: after
228 and 244, before 245 and 246 (it changes the same files).

## Why

Receipts re-run on a red that a two-minute run would have caught: gates207
twice, gates242 twice, gates183 three times, gates176 twice, each a whole suite
(twelve minutes LIGHT, about an hour FULL with Tier A down) under a session
watching it. The pre-check rule exists in CLAUDE.md ("a pre-check runs EVERY
gate the receipt runs, not the one that was red last time") and nothing enforces
it: a receipt can be armed on a tree nobody has linted.

## Steps

0. **Re-read the premises** (how `receipt_mode.py` computes the span and its
   paths; where the wrapper and `four_gates.sh` take their arguments; how
   `tools/union_check.py` already finds Python files that import a module, since
   the same AST walk answers "which tests import the modules this span touched";
   what `make lint` costs in wall time on gx10-2). Record what does not
   reproduce.

1. **`make precheck`**: `make lint`, then one pytest over the SPAN's test set:
   every `tests/**/test_*.py` the span changed, plus every test file whose
   imports (by AST, through `tools/union_check.py`'s walker or a sibling) name a
   module the span changed, `-m "not live and not replay"`, with the collected
   count printed before the verdict and a denominator check that the set is
   non-empty when the span touched code (an empty set over a code span is a red,
   not a pass). On success it writes `.precheck/<tree-id>` (gitignored) with the
   tree id it certified.

2. **The receipt refuses to arm without it**: `four_gates.sh` and the wrapper
   read `.precheck/<tree-id>` for the tree they are handed and exit with a named
   code when it is absent or names another tree; `--no-precheck "<reason>"` is
   the one override and is logged, as `--cross-hold` is. The box census and the
   guard are unchanged.

3. **Tests**: the span's test set computed on a fixture repo (a changed module
   whose importer is a test in another directory; a changed test file; a docs
   span giving the empty set with no red); the marker written only on green; the
   refusal driven against a missing and a mismatched marker; the override logged.
   Every arm that drives the real script pins its mode (242's seam) and stubs
   `make` (180's rule).

4. **Record** in results 247 the precheck's wall time on a LIGHT span and on a
   FULL span against the receipt's, so the saving is a figure and not a claim.

## Acceptance

Results 247; receipt FULL by the classifier (`Makefile` and `four_gates.sh`
are shared infrastructure), announced to gx10-1. The rule line in CLAUDE.md
(the pre-check rule) gains "enforced by `make precheck`, 247" in the same push.
