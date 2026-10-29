# 283: the push gate remembers where it was before it rebased

no-row-moved: this landing is the record's own gates -- `tools/push_gate.sh`,
`tools/union_check.py`, `tools/four_gates.sh`, `tools/window_receipt.sh` and the
`Makefile`'s `test` target. It serves `docs/architecture/personality.md` section
14's rule (the record's gates), the brief says no row moves, and none does:
nothing under `brain/`, `mind/`, `perception/`, `body/` or `console/` is
touched, no unit was restarted and no faculty, surface or behaviour of the robot
changes.

Box **gx10-1** (`Etc/UTC`), 2026-10-29. Brief
`docs/tasks/283-the-push-gate-remembers-where-it-was-before-it-rebased.md`, read
at `origin/main`, blob `206e4fd6fb76c60084901af9d772ddd021840506`, with the
**AMENDMENT of 2026-10-25 16:16Z** (step 5, the docs-union route) and the
**AMENDMENT of 2026-10-29 03:25Z** (step 5 broadened, the receipt's LIGHT path).
Raw material under `bench/283/`.

## 1. The receipts, and the mode in the classifier's own words

`######## MODE FULL  (classifier rc=1, tool tools/receipt_mode.py)`, whose
reason lines are the three the brief's own span produces:

    FULL: Makefile is shared test infrastructure (Makefile), which reaches tests this span does not name
    FULL: tools/four_gates.sh is shared test infrastructure (tools/four_gates.sh), which reaches tests this span does not name
    FULL: tools/window_receipt.sh is shared test infrastructure (tools/window_receipt.sh), which reaches tests this span does not name

**RECEIPT 1, GREEN** (`~/bench-archive/283/gates283.log`, gates under
`~/bench-archive/283/gates/`): FULL, tree `2ba168bb`, HEAD `110d5683`,
`dirty-lines-before 0` / `dirty-lines-after 0`,
`RECEIPT end 2026-10-29T06:37:19Z sum-of-exits 0 over 5 gates: lint 0 test 0
test-overlay 0 test-orders 0 test-clock 0`, `######## DONE (mode=FULL
four_gates=0 engine=0)` at 06:46:33Z, Tier A stopped by the receipt
(`docker stop rc=0`, `TierA=000 (expect 000)`) and back up at the end. The
`test` gate's two pytest summaries, both read: `10786 passed, 16 skipped, 17
deselected, 1 xfailed ... in 685.80s` for the suite and `5 passed, 2 skipped,
10813 deselected in 73.54s` for the replay arm.

**AND THAT RECEIPT CANNOT DEMONSTRATE STEP 5'S DEFECT, WHICH IS THE POINT OF
SAYING SO.** FULL takes the engine outage, so its replay arm runs exactly as it
should -- with the GPU to itself -- which is the state step 5 moves the replays
INTO, not the one it removes them from. The defect is a LIGHT receipt's: engine
up, the replay child competing for the one GPU. So this receipt is the
COMPLEMENT arm, and it printed the complement's line live:

    replay-set IN SCOPE: this receipt is FULL, which stops the engine before its gates,
    so `make test`'s SECOND invocation ran the replay arm for real

`gates294`'s red (results 294 part 6.4) remains the only measurement of the
fault itself; the LIGHT half here is pinned by test, not by this receipt, and a
FULL green is ABSENT about the LIGHT path rather than clean.

**RECEIPT 2, AND WHY IT EXISTS.** While receipt 1 ran, gx10-2 landed 296 step 2
-- `91629276`, 16 paths, 8 of them CODE under `brain/` and `tests/rules/`
(`tools/union_check.py` exit 3, run as its own call). A rebase after a receipt
that brings code voids it, and the docs-union route is off by that verdict, so
receipt 1 certifies a tree that can no longer be pushed. The receipt was retaken
on the union (the rebased tree, 296 included).

**RECEIPT 2, GREEN, AND IT IS THIS LANDING'S RECEIPT**
(`bench/283/gates283b-receipt.txt`, `bench/283/gates283b-watcher.log`, raw under
`~/bench-archive/283b/`): unit `gates283b`, FULL, tree `da8b77bf`, HEAD
`78e89fbb`, `dirty-lines-before 0` / `dirty-lines-after 0`, `RECEIPT end
2026-10-29T12:29:24Z sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0
test-orders 0 test-clock 0`, `######## DONE (mode=FULL four_gates=0 engine=0)`
at 12:38:20Z. Tier A was stopped at 11:03:55Z (`TierA=000 (expect 000)`) and
answers 200 again afterwards on its live argv's port, 18300. The clock gate's
verdict is its `--check` line and not a FAILED count: `OK: the 5 known
artefacts` at each of +30, +180 and +400 days. Pushed at 2026-10-29T12:39:05Z,
`ON ORIGIN 78e89fbb`, and `PREPARED-BASE cleared: 4 of 4` -- section 2's clear
path on a real push, for the first time.

A results file inside a receipted tree cannot carry its own receipt's numbers,
so these arrived in the docs-only push immediately after the landing -- which is
also the first live use of `--direction outgoing` (section 3).

## 2. Step 1: the base is persisted, and the condition the brief did not state

`--prepare` computed the base, printed it, and let it die with the process.
`do_prepare` now calls `prepare_ref_write` and `do_push_docs_union` reads it
back through `prepare_ref_base_for_head` (symbols, not line numbers: this file
is edited on both boxes):

| ref | holds |
| --- | --- |
| `refs/worktree/push-gate/base` | the merge-base `--prepare` reported, which is the value the union route needs |
| `refs/worktree/push-gate/head` | the pre-rebase HEAD |
| `refs/worktree/push-gate/onto` | the `origin/main` it rebased onto |
| `refs/worktree/push-gate/result` | the HEAD the rebase produced |

Cleared by every route that moves origin (`--push`, `--push-docs-union`,
`--push-docs`) after `verify_at_origin`, because a base recorded before a
landing is a stale base and clearing only where the value is READ is how a stale
instrument survives.

**THE READ HAS TWO CONDITIONS AND `prepare_ref_why` PRINTS WHICHEVER DECLINED.**
A silent fallback to the old computation is the pre-283 behaviour wearing the
fix's name.

1. `result` is still HEAD (the brief's condition): otherwise the stored base is
   about a tree nobody is pushing.
2. **The receipted tree is NOT the tree the prepare produced.** This one is
   mine, and this landing's own push found it, not review. The union route asks
   what arrived SINCE THE RECEIPT -- it is the one case where a receipt survives
   a rebase -- so the stored base is the incoming boundary only when the prepare
   came AFTER the receipt. Prepare first and receipt the rebased tree, which is
   the order this box was forced into at 05:08Z (origin had moved five commits,
   293's landing, before a receipt could be armed), and the stored base makes
   the rebase's own arrivals look incoming: three of those paths are CODE
   (`brain/src/brain/integrations/roon.py`,
   `tests/rules/test_roon_music_skill.py`, `tests/rules/test_roon_transport.py`),
   so the route would have answered "the incoming span is not docs-only; retake
   the receipt" about code the receipt had already covered -- a FULL window,
   about 58 minutes with Tier A down, refused for nothing. The discriminator is
   the one argument the route already takes: the receipted TREE.

**THE NAMESPACE IS A DELIBERATE DEVIATION, AND THE BRIEF ALLOWED ONE** ("or an
equivalent the box's rules allow"). The brief said `refs/push-gate/`; ordinary
refs are SHARED by every worktree of a repository and this box runs a worktree
per task (20+ in `git worktree list` today), so two agents preparing at once
would each read the other's base -- the shared-scratch-path fault with a ref
instead of a filename. `refs/worktree/` is git's own per-worktree namespace, and
the isolation was measured before the code was written (git 2.43.0): a ref
written in this worktree answers `fatal: Needed a single revision` in the main
checkout. `test_THE_PREPARED_BASE_REFS_ARE_PER_WORKTREE_AND_NOT_SHARED` drives
`--prepare` inside a real worktree of the fixture repo and asserts the main
checkout cannot see it.

## 3. Step 2: an empty incoming set is refused when origin moved

`union_check.py`'s `main` prints BOTH populations on one line before any
verdict, and refuses an empty incoming set over two differing revisions with the
brief's sentence. From this box's own `--prepare` at 05:08Z, the non-empty case:

    populations: incoming 9  scanned 434   (base 74578e6e75a9... = 74578e6e75a9...; head origin/main = 90472547cd30...)

New exit **5**, declared in the tool's docstring beside the four it had.
`--direction outgoing` turns the refusal off for `--push-docs`, whose span is
what it is about to push: two differing revisions with an empty diff are an
empty commit or a revert pair there, not a wrong base. The default is the strict
reading, so every caller written before this landing gets the refusal.

**A MEASURED LIMIT, AND IT IS WHY STEP 1 EXISTS.** Exit 5 cannot fire on the
pre-fix sequence. The wrong base that sequence produced was `merge-base HEAD
origin/main` taken after a rebase, which IS `origin/main`: the two arguments are
then the SAME COMMIT, so the tool says "origin did not move" -- true about the
pair it was handed and false about the world. Results 251's harmless arm (a
prepare onto an origin that had not moved) hands it an identical pair, so from
inside `union_check.py` the two cases are indistinguishable, and no cleverness
there could separate them. Exit 5 guards a base that DIFFERS from origin/main
with nothing between them -- a stale or mis-derived one. I built it as ruled and
wrote the limit down rather than widening the tool on my own authority; the arm
it produced (`test_THE_UNION_ROUTE_CHAINS_ON_THE_EMPTY_SPAN_REFUSAL`) lands an
EMPTY commit on origin after a prepare and asserts the route CHAINS on the exit
-- nothing was pushed. The brief rules that benign shape refused too, and the
tool prints both trees so a reader can see which it was.

## 4. Step 5: the LIGHT path runs no replay, and the omission carries a count

`make test` is two pytest invocations and the second IS the replay arm, so
`four_gates.sh`'s own refusal -- "A LIGHT receipt runs lint and one test: no
replay arm, so no reason to stop an engine" -- was prose about a command that
ran the arm, for 36 days. `REPLAY_GATE ?= 1` keeps a bare `make test` whole;
`REPLAY_GATE=0` replaces the second invocation with a `--collect-only` of the
same selection, so the omission prints the set's SIZE instead of the word
"omitted". `four_gates.sh` passes it under LIGHT only (`MAKE_VARS`, ONE `make`
call site for both modes, because a `make` line per mode is how a gate list and
a gate command drift apart); `push_gate.sh`'s `union_lint` passes it always,
which is step 5's 2026-10-25 half -- the docs-union route's requirement is `make
lint` plus `union_check.py` and never the replay selection, and a record-only
push failed at exit 12 on GPU headroom because of it.

The replay set, measured here 2026-10-29T04:35Z on this tree
(`uv run pytest -q -m replay --collect-only`, the live venv, PYTHONPATH over the
worktree's four src dirs): **6 of 10,796 collected in 3.78 s**. That is the cost
of the count and the reason it is affordable -- collection imports and does not
run, so it touches no GPU.

The `test` gate's verdict, either way:

* LIGHT: `replay-set OUT OF SCOPE: <N>/<M> tests collected ..., COLLECTED AND
  NOT RUN (REPLAY_GATE=0, 283 step 5)`, and `replay-set UNREAD ... THIS IS NOT A
  ZERO` when no collection line is there -- the branch a stubbed run reaches and
  the one the arm asserts.
* FULL: `replay-set IN SCOPE: this receipt is FULL, which stops the engine
  before its gates`.

The stale clauses were corrected rather than left: `four_gates.sh`'s refusal now
says the clause is true SINCE 283 and was prose before it, and
`window_receipt.sh`'s header names `REPLAY_GATE=0`.

## 5. The arms, seen to fail first

`bench/283/prefix_demo.sh` builds a throwaway worktree at the merge-base, copies
in ONLY the four test files, and runs the new arms against the OLD tools: **15
of 16 fail** (`bench/283/prefix-demo.log`, re-run on the rebased base at
05:08Z). The one that passes is `test_A_BAD_DIRECTION_IS_A_USAGE_REFUSAL` --
pre-fix an unknown `--direction` makes argv four words long and the tool exits 2
on arity, so it is a usage arm and not a defect arm. Said here because 15 of 16
reads as 16 of 16 unless the exception is named.

The brief's three arms, each with the figure that discriminates:

1. **`--prepare` then `--push-docs-union` on a fixture repo**, receipt taken
   BEFORE origin moves, which is the route's whole reason to exist. Pre-fix the
   route printed `incoming paths (0)`, `incoming verdict 0` and **landed**
   (`ON ORIGIN`) over a span holding one path, `docs/other.md`. Post-fix:
   `incoming paths (1)`, the path named, `union base: the PERSISTED pre-rebase
   base`, and `computed-today base would have been <sha> -- A DIFFERENT COMMIT`.
   The route lands either way, which is why this defect survived a landing, so
   the arm asserts the COUNT and never the exit code.
2. **The `paths = []` arm of `union_check.py`**: passes pre-fix (rc 0), refuses
   post-fix (rc 5) with the sentence and both populations.
3. **The did-not-move arm still passes**: rc 0 and `origin did not move`.

Step 5's three: the LIGHT path's argument asserted through a `make` stub that
now records its argv, the FULL path asserted to carry no override on ANY gate
line (the complement a narrowing usually leaves unwritten), and the `Makefile`
driven with a recording `UV=` -- two invocations either way, the suite's own
selector byte-identical, only the second line changing.

## 6. Six corrections of my own

1. **Exit 16, not 15.** My first cut gave `--prepare`'s refusal exit 15, which
   `--take-window` has used since 240.
   `test_NO_TWO_REFUSALS_WITH_DIFFERENT_REMEDIES_SHARE_AN_EXIT_CODE` found it:
   two remedies, one number, and a chainer would have been told the wrong thing.
2. **`return 1` entered the exit-code table.** The same test then read my
   helpers' `return 1` as a refusal code the script can never emit, because its
   pattern matches `exit|return <N>`. The helpers use a bare `return` and the
   file says why.
3. **A pin widened, with its reason.** `make "$g" ${MAKE_VARS+...}` stopped
   matching `test_THE_CENSUS_CALL_SITS_INSIDE_THE_GATE_LOOP`'s
   `make <target> >"$DIR/` pattern -- the pin doing its job. Widened to "target,
   any words, redirect" rather than to the new literal.
4. **280 step 5's `-rs` pin split rather than loosened.** The collect-only line
   is a third pytest line and is NOT a run, so `-rs` on it would name the skips
   of a run that did not happen; the arm now asserts two RUNS with `-rs` and
   exactly one collection.
5. **My first version of the main union arm took the receipted tree id AFTER the
   prepare**, which is the other shape entirely, and it passed for the wrong
   reason until section 2's condition 2 existed to refuse it. Both shapes are
   arms now.
6. **The first announcement I sent was about a tree nobody could push.** I
   announced tree `4dd5d114` at 05:04Z and `arm_watcher.sh` then refused to arm
   (`origin/main is NOT an ancestor of HEAD ... behind 5 commit(s)`), so the
   line had gone out before the gate had agreed the tree was pushable. The
   superseding line names the real tree. The gate's refusal is the one that
   saved a window here, not my reading.

## 7. The hold, and the one line the planning session is owed

A push hold from gx10-2 arrived mid-build (tree `bd568613`, due
2026-10-29T06:23:23Z) and was recorded with `tools/push_gate.sh --hold-from` so
this box's own gate refused rather than my memory holding the line. It was then
reported STALE -- that tree was 293 parts 1 and 3, already on origin at
`9231dd68` -- and cleared with `--hold-done`; the take refs on origin were read
directly (`git ls-remote origin 'refs/push-take/*'`, empty) rather than taken
from the message.

**The announcement carried no mode, which is correct** (CLAUDE.md: "an
announcement names no mode before arming") **and `hold_write` refuses a record
without one** -- it demands `LIGHT|FULL`. `FULL` was recorded as the
conservative placeholder, and that is a fact about this box's record and not
about their receipt. The mode field is display-only in that file. The contract
mismatch between the announcement's shape and the recorder's requirement is the
one line this file hands the planning session.

## 8. Step 4: the first landing that used the persisted base

**The WRITE path ran live; the READ path has not run on a real push.**
`bench/283/prepare-write-path.log` is this box's own `--prepare` at
2026-10-29T05:08Z: base `74578e6e75a9`, head `03b7897f70ab`, onto
`90472547cd30`, result `e68e5b07bafd`, with the four refs read back out of
`git for-each-ref refs/worktree/push-gate/`.

This landing's own push does NOT read them, and the reason is section 2's
condition 1: the results commit moves HEAD off `result`, so
`--push-docs-union` declines the stored base, says so in
`prepare_ref_why`'s words, and computes `merge-base HEAD origin/main` -- which
is the right base for that shape, nothing having arrived since the receipt. So
the first landing to USE a persisted base is still owed, and it will be the
first `--prepare` that follows a receipt rather than preceding one: a receipt,
then a docs-only arrival on origin, then `--push-docs-union`. Whoever takes it
greps for `union base: the PERSISTED pre-rebase base`.
