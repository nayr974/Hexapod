# Nightly five-gate runs on gx10-2

One line per night, appended by the box at its next push. Task 193 step 3,
RYAN-DECISIONS 76. The runner is `tools/nightly_receipt.sh`, the unit and timer
are `deploy/gx10-2/hexapod-nightly-receipt.{service,timer}`, and the full
verdict, per-gate logs and anchored failure lines for each night live on the box
at `~/bench-archive/nightly/<date>/` (they are not committed: the 5 MB rule, and
a per-gate log is tens of thousands of lines).

**WHAT A GREEN LINE HERE MEANS, AND WHAT IT DOES NOT.** It means origin/main
passed all five gates in a tmpfs worktree on gx10-2 — deliberately the shape
gx10-1 receipts in, with **no `.venv` under the worktree**, asserted on both
sides of the run. It does **not** stand in for a gx10-1 receipt: this box has no
Tier A engine to stop, no golden replay recordings (they live only in gx10-1's
`~/bench-archive/31`, under the 5 MB rule), and no robot. A green nightly says
the tree is green in that shape on this box, and nothing more.

**WHY IT EXISTS.** Once landings go LIGHT (two gates) under decision 76, nothing
in the ordinary push path runs `test-orders`, `test-clock`, `test-overlay` or the
replay arm unless a span classifies FULL. A tree can therefore go red in a way no
landing would catch — a clock literal the calendar walks past, an order
dependence, a collection change — and the first reader to find out would be
whoever next pushed a FULL span, hours or days later. This run is the thing that
notices.

**AND IT RUNS THE OTHER BOX'S SHAPE ON PURPOSE.** On 2026-10-15 gx10-2 pushed two
test files that were green here and **ten deterministic failures on gx10-1**,
because both fixtures assumed `$REPO/.venv` exists — true in a main checkout,
false in a worktree, and every receipt on gx10-1 is taken in one. CLAUDE.md
already carried that sentence; what it could not do was make this box ever run
the shape. A nightly that grew a `.venv` would quietly go back to testing gx10-2
twice, which is a second opinion from the same witness, so its absence is
asserted rather than assumed and a `.venv` found at either end aborts the run.

A **RED** nightly is a message from gx10-2's session to the planning session that
morning, carrying the failing tests by name. A **GREEN** one is recorded here and
not announced. An **ABORT** (exit 3) is neither: it means the runner could not
run — no resolvable venv, a fetch failure, a worktree that already held a
`.venv` — and it is recorded as a lost measurement, never as a green.

`test-clock`'s expected state is **five known artefacts**, not zero, so its
verdict line is the instrument there and a bare anchored-FAILED count on its log
reads those five as failures. The failing-names section below excludes it by
name for that reason.

| date | tree | verdict | notes |
|---|---|---|---|
