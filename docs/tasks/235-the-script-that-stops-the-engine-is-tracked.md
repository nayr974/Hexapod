# 235: the script that stops the engine is tracked

Box: **gx10-1** (its own wrapper; a tools path, so a receipt). Author: the
planning session, 2026-10-19 11:5xZ, on gx10-2's and gx10-1's reads of
2026-10-19. Serves **`docs/architecture/personality.md` section 14's rule**
(the record's gates). Third person.

## The fault

`window_receipt.sh`, the wrapper that stops Tier A for a FULL receipt
(`docker stop -t 30 qwen38-flash`) and carries the restart guard written after
Tier A was down 62 hours (2026-10-10 to 10-12), is on origin zero times and
never has been: 419 lines in `~/bench-archive` beside five dated `.bak` copies,
grown fourfold in three days, while CLAUDE.md cites `window_receipt.sh:78` as
though a reader could open it. The `box_census.sh` no-caller fault on the one
file standing between that box and another 62-hour outage; and on 2026-10-19
four FULL receipts ran without it (brief 234), which nothing could see because
the file that should have run is not in the tree.

## Steps

0. **Re-read the premises** (the wrapper's current text against its `.bak`
   copies; which receipts of the last three days invoked it, from
   `~/bench-archive/*/` logs by argv; what `four_gates.sh`'s header asks of a
   caller). Record what does not reproduce.

1. **The wrapper becomes `tools/window_receipt.sh`**, with its restart guard
   (the transient unit armed before the stop, refused if it did not arm,
   cancelled only on a confirmed-up finish) and its engine stop, derived paths
   (no `~/Repos` spelling; the repo root from its own location, stated), and the
   `.bak` copies retired to `~/bench-archive/235/` with their shas in the
   results. CLAUDE.md's `window_receipt.sh:78` citation is re-pointed by the
   planning session at the landing.

2. **A test with `docker` and `systemd-run` stubbed on PATH** drives the whole
   path: the guard armed before the stop, the stop refused when it did not arm,
   `four_gates.sh` called with `--engine-outage tier-a`, the restart on a clean
   finish, the guard left armed on an unconfirmed one; one arm for the 62-hour
   shape (the caller dies between the stop and the gates: the armed unit's
   command line is what the stub recorded).

3. **The calling convention is one line in `four_gates.sh`'s header** naming the
   tracked wrapper, and `arm_watcher.sh` refuses to launch `four_gates.sh` with
   `--engine-outage` except through it (or 234's verification catches it, which
   is the belt to this brace).

## Acceptance

Results 235; receipt by `tools/receipt_mode.py`, announced to gx10-2; the first
FULL receipt after it taken through the tracked wrapper, its `docker inspect`
before and after in the results. Order on gx10-1: after 232's publish and 210
step 4, before anything that needs a FULL receipt. No personality.md row moves.
