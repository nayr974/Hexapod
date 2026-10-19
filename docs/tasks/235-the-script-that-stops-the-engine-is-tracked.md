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

STEP 0 2026-10-19 13:51Z (gx10-1): NONE of the last three days' receipts invoked the wrapper: 5 of 5 launches (gates227, 227b, 227c, 225, 232pub) went directly to `four_gates.sh`, 4 declaring `--engine-outage tier-a`, 0 via `window_receipt.sh`; untracked AND uncalled. Shas captured for retirement (live 78fc66ad; 161fcbd2, 9a263688, 82a27924, c8ce8d81, 60a7509d). Two premises of this brief do not reproduce and are not built on: the newest `.bak` is LARGER than the live file because a caution was deleted, and that caution is obsolete, not lost (`receipt_mode.py` now honours `UV_PROJECT_ENVIRONMENT`, then the worktree's venv, then the main checkout's via `--git-common-dir`, and raises to FULL when none exists), so step 1 does not restore it; and the wrapper computes its own `MODE` independently of `four_gates.sh`'s, so step 2's stubbed test drives BOTH sides or asserts an agreement nothing enforces.

LANDED AND DONE 2026-10-19 14:26Z (gx10-1): code cdc1238f and results e80f8095 on origin; `tools/window_receipt.sh` tracked (563 lines; 0 to 1 at origin), `tools/arm_watcher.sh` refusing (exit 8) a command that declares `--engine-outage` and names `four_gates.sh` without the wrapper, scanned over the whole command and not `argv[0]` (the live callers spell `bash tools/four_gates.sh`); no fallback where the derived repo root cannot resolve (exit 91: outside a checkout `$HERE/..` is `$HOME`, exactly where the file lived); gates235 LIGHT green on tree aac6b6e6 (14:12:29Z to 14:23:07Z, 9,571 passed plus 16 skipped, +24 = 19 wrapper arms + 5 watcher arms); `four_gates.sh` untouched (cmp at three points); step 3's header line deferred into 234 with the cross-reference both ways. OWED, the honest limit: the first FULL receipt taken THROUGH the tracked wrapper with `docker inspect` before and after; the stop and the 62-hour guard are tested and unexercised in production until then (results 235, its owed part). Found while porting: `UV_PROJECT_ENVIRONMENT` was exported about 180 lines BELOW the wrapper's classifier call, so the wrapper and `four_gates.sh` asked `receipt_mode.py` with different inputs and agreed anyway (both routes land on one interpreter here); fixed. The stray `~/bench-archive/window_receipt.sh` retired, six files preserved under `~/bench-archive/235/`. No personality.md row moved, by the brief's acceptance.

RIDER LANDED 2026-10-19 19:47Z (gx10-1, a8ab69db with results 235's production-run part at f167c8af, read from origin at the 19:47Z check-in): the restore guard's default ceiling is 90 minutes (the ceiling plus the engine load; 70 fired inside the serve wait on the first production run through the wrapper, the wrapper and the guard both running `docker start`, the second a no-op), and a bad ceiling refuses.
