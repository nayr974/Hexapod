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
| 2026-10-16 | `c5717945` | **RED** sum-of-exits 4 over 5: lint 0 **test 2** test-overlay 0 **test-orders 2** test-clock 0 | 09:30:48Z → 10:33:29Z against `origin/main` 38ae477a. **The 18 failures are one family and gx10-2's session caused them**: every one is in `tests/test_four_gates.py`, every one is an arm that drives the REAL receipt script, and the receipt voided (exit 97, no `RECEIPT end` line) because the box census found a foreign pytest tree. The foreign tree was mine — targeted `pytest tests/rules/...` calls and one `make test` (09:45–09:53Z) run while 202 was being built, inside the nightly's own gates. That is the 2026-10-02 overlap with the actor reversed, and the rule it produced is the one that was broken: **two strands on one box are serialised by the session that can see both**, and a timer starting one of them does not change who could see both. Recorded as a crossing, not absorbed. The proof is unrecoverable: pytest swept the `tmp_path` that held each void line, so the mechanism is stated from my own run's identical void (`CENSUS-PROC … cgroup=…/hexapod-nightly-receipt.service`) and from the timing, never as a measurement of the nightly's own. **AND THE STRUCTURAL HALF IS WORSE THAN EITHER RUN**: those arms stub `make` and then drive the REAL `tools/box_census.sh`, which is deliberately unforgeable (no env override, an absolute `$REPO/tools/box_census.sh`), so the nightly reds against any pytest on the box INCLUDING ITS OWN SESSION'S, and a reader attributes it to whatever happened to be in the tree. A gate that fails on the clock trains the push past it. The repair is for those arms to drive a copy of the script in a tmpfs tree beside a STUB census, leaving the tracked census unforgeable — routed to the planning session as its own brief, not taken inside 202. |
| 2026-10-16 | `a17ea654` | **RED** sum-of-exits 4 over 5: lint 0 **test 2** test-overlay 0 **test-orders 2** test-clock 0 | 00:59:54Z → 02:00:34Z against `origin/main` b8f25d35. **ATTRIBUTED 2026-10-16 (205 step 3), and this is the nightly's one GENUINE red of the day.** 10 anchored failures: `test_reconcile_collection.py` **9** and `test_arm_watcher.py` 1 (the first reading of this row said 4 for the reconcile file, from the relayed count in brief 205 rather than from the log's own names — read by name, it is nine). **Reproduced at that commit rather than theorised**: a detached worktree on `/dev/shm` at `b8f25d35` with the nightly's own env gives exactly those 10, and the same two files at `7a24dea6` give 31 passed. The cause is in the failure's own words — `no interpreter at …/repo/.venv/bin/python` — which is 192's fixtures assuming a `.venv` that no worktree has, the fault gx10-1 had already found and named in this very commit's own handoff. **It was fixed at `4efed15b`, committed 02:07:44Z — 1 h 08 m after the nightly started and 7 min after it ended.** So the nightly was right to be red and had no way to say so; what it lacked was any line distinguishing a known, already-fixed defect from a new one, which is the same gap the census family leaves at the other end. The `test_four_gates.py` failures in the same run are the census family and are explained by the row above. |
