# 283: the push gate remembers where it was before it rebased

**Serves `docs/architecture/personality.md` section 14's rule** (the record's
gates; no row moves). Box: gx10-1 (`tools/push_gate.sh` and
`tools/union_check.py` are its). Results:
`docs/results/283-the-push-gate-remembers-where-it-was-before-it-rebased.md`.
Receipt by the classifier, mode as it falls, the reason line quoted in
results. After 280.

## Why

gx10-1's reading at 274's landing (2026-10-25 09:xxZ; results 274 names the
line): `--push-docs-union` asserts the incoming span at `push_gate.sh:1159`
from `merge-base HEAD origin/main` at `:1158` and rebases itself at `:1163`,
so used as designed it measures a real span. But `--prepare` rebases too
(`:1100`), keeps its pre-rebase HEAD only in a shell variable (`:1099`), and
nothing persists it; a `--prepare` followed by `--push-docs-union`, the
sequence the file's own header presents as the workflow, hands the union route
an empty span and it prints `incoming paths (0)` and verdict 0. Results 251's
2186-2200 part recorded the mechanism for the arm where origin had NOT moved,
where an empty span is harmless; the arm where origin HAD moved and six paths
sat unclassified was the complement left unwritten. And `union_check.py`
guards the wrong population: `--min-tracked` refuses an empty SCANNED set
(`:208-211`) while nothing refuses an empty INCOMING set (`paths = []` returns
0 through `:198`, `:208`, `:212`, `:220`); its docstring at `:17-24` states the
very fault it leaves open on that axis.

## Steps

1. **The base is persisted.** `--prepare` writes its pre-rebase HEAD to a ref
   under `refs/push-gate/` (or an equivalent the box's rules allow), with the
   origin/main it rebased onto; `--push-docs-union` reads that ref when live
   HEAD equals the rebased result and uses it as the base, printing which base
   it used; absent the ref it computes as today. The ref is cleared on the
   push.
2. **An empty incoming set is refused when origin moved.** `union_check.py`
   takes the pre-rebase base and origin/main; when they differ and `paths` is
   empty it exits non-zero with "origin moved and nothing incoming: base is
   wrong"; when they are equal the empty set is printed as "origin did not
   move" and passes. The denominator line names both populations.
3. **Tests.** A `--prepare` then `--push-docs-union` sequence on a fixture
   repo sees `incoming paths (0)` pre-fix and the real count post-fix; the
   `paths = []` arm of `union_check.py` is seen to pass pre-fix and refuse
   post-fix; the did-not-move arm still passes.
4. Results: the three arms, the ref's name, and a line naming the first
   landing that used the persisted base.

Constraints: the hold protocol (240) and the receipt modes (decision 76) are
unchanged; nothing live is touched; `-m "not live"`; report once at DONE in
the fixed shape.

## AMENDMENT 2026-10-25 16:16Z: STEP 5, A DOCS-ONLY PUSH IS NOT HOSTAGE TO GPU HEADROOM (gx10-1's finding, 2026-10-25 16:1xZ)

`--push-docs-union`'s union test runs the replay selection as its second invocation (`UNION-TEST 1308`), so a record-only push on gx10-1 fails at exit 12 whenever the replay child hits a CUDA allocation failure; it did at 16:11Z on a clean diff (16 kernel `NV_ERR_NO_MEMORY` lines inside the child's window, the same signature as 15:01Z, results 130's family). The docs-only route's requirement (CLAUDE.md) is `make lint` on the union plus `union_check.py`: the replay selection is not part of it. Step 5 (gx10-1): the union route's test gate runs the suite with `-m "not replay"` (the replays are the perception landing's gate, not the record's), the omission printed in the receipt line by name; a test drives the route on a fixture with a replay-marked test that would fail and sees the docs push proceed, and a code path in the span still refused. Until it lands, a docs push blocked this way rides the next FULL receipt, as 275's results do.

## AMENDMENT 2026-10-29 03:25Z: STEP 5 BROADENED, A LIGHT RECEIPT ON gx10-1 RUNS NO REPLAY (gx10-1's finding in results 294's 6.4 part)

LIGHT takes no engine outage, so on gx10-1 its `make test` second invocation (the replay selection) competes with the live engine for the one GPU and any span can red on contention it did not cause; gates294 redded that way (two GPU arms outside a tools-only span, one SIGSEGV 139, 20 of 20 in-window NVRM NV_ERR_NO_MEMORY lines, Tier A up). The NVRM lines are the replay arm's own detector, never evidence about the engine. Step 5 now: the receipt's LIGHT path on gx10-1 runs the suite with `-m "not replay"`; replays run only inside FULL, where the engine is down by design; the classifier already sends every `perception/` path and every replay-marked test to FULL, so no replay-relevant span loses its replays. The LIGHT verdict line names the replay set OUT OF SCOPE by count. Test: the LIGHT path with `make` stubbed asserts the `-m` argument; the FULL path asserts the replay invocation is still present. 294 re-receipts LIGHT after this lands.
