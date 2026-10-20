# 234: a receipt does not announce an outage it cannot see

Box: **gx10-2** (owner of `tools/four_gates.sh`; a tools path, so a receipt).
Author: the planning session, 2026-10-19 11:5xZ, on gx10-1's measurement
(results 225, the outage part) confirmed by gx10-2 on its own tree. Serves
**`docs/architecture/personality.md` section 14's rule** (the record's gates).
Third person.

## The fault, measured

`four_gates.sh --engine-outage tier-a` is a bare declaration that nothing in
the script verifies: `grep -cE "^[^#]*docker" tools/four_gates.sh` returns 0 on
both boxes (every docker match is a comment; `arm_watcher.sh` has none). All
four of gx10-1's FULL receipts on 2026-10-19 invoked `four_gates.sh` directly
under `arm_watcher.sh`, and `window_receipt.sh`, the wrapper that runs
`docker stop -t 30 qwen38-flash`, was in none of their argv; so four receipts
printed `grid: verdict CLEAR (declared outage: tier-a)` while `qwen38-flash`
read `StartedAt 2026-10-18T21:14:57Z`, `RestartCount 0`, running throughout. A
tool printed a figure about the world that nothing verified, the shape 233 fixed
one flag over.

A second defect in the same file, the dangerous one: the header's stated reason
for FULL's engine stop ("the replay arm SIGSEGVs with the engine resident")
contradicts the record. Results 130's flake tally says "engine residency is not
the discriminator", from a within-receipt constant-engine pass/fail pair (the
same arm passing in `make test` and dying in `test-orders` twenty minutes later
with the engine at 89,217 MiB throughout), and points at accumulated process and
driver state after further complete suites. Any future relaxation of the stop
would be reasoned from that sentence. Verifying the flag while leaving the
reason wrong is worse than today.

What this does NOT support: relaxing or removing FULL's engine stop. gx10-1's
read gives 0 of 7 replay executions producing the signature with stderr at the
healthy baseline and declines a p-value because the per-execution base rate was
never established; gates227b's 4 NVRM lines are recorded not attributed. Four
windows is not a rate. The brief makes the flag honest; the outage stays.

## Steps

0. **Re-read the premises** (`four_gates.sh`'s header and its `--engine-outage`
   handling; `arm_watcher.sh`; results 130's flake tally and the flake rule in
   CLAUDE.md; what `receipt_mode.py` says FULL means). Record any line that does
   not reproduce.

1. **The flag is verified or refused.** With `--engine-outage <name>`,
   `four_gates.sh` reads the container's state itself (`docker inspect` of the
   named container, `.State.Running` and `.State.FinishedAt`) before gate 1 and
   REFUSES to start if the container is running, naming the caller's wrapper as
   the thing that did not run; a printed caveat is not the repair (the ANNOUNCE
   line's caveat did not stop twelve being read as four). The grid line prints
   the verified state beside the declaration.

2. **The header's reason follows the record.** The sentence about the replay arm
   and a resident engine is replaced by what results 130's tally supports
   (accumulated process and driver state across complete suites; residency not
   the discriminator; the stop kept because the per-execution base rate is
   unknown and four windows are not a rate), with the tally cited by its file.

3. **Tests.** A fixture with a running container refuses and names the wrapper
   (the live defect by reverse-apply: the pre-fix script prints CLEAR with the
   container running); a stopped container proceeds; no `--engine-outage` is
   unchanged; the header's sentence is pinned by a test that greps the file for
   the old claim and asserts its absence (the 2026-10-09 pin shape).

## Acceptance

Results 234 with the reverse-apply red; receipt by `tools/receipt_mode.py`,
announced to gx10-1. Order on gx10-2: after 226. No personality.md row moves.
The sibling half, gx10-1's untracked `window_receipt.sh`, is brief 235.

LANDED AND DONE 2026-10-20 02:58Z (gx10-2): on origin at 4279ab27 with results 234; gates234 FULL green on tree ba4bee90 (01:48:19Z to 02:57:05Z, 5 gates 0, 9,667 passed plus 14 skipped identical across the three orders, clock green at all three offsets), FULL because the receipt gate classified a change to itself (`four_gates.sh` is shared test infrastructure). `--engine-outage` reads `docker inspect` and REFUSES when the container runs, naming the caller's wrapper; it proceeds on an unreadable docker with the grid line saying which; the header's reason follows results 130's tally and the stop stays; 235's six bare `window_receipt.sh` basenames re-pointed to `tools/window_receipt.sh` (6 to 0, pinned). The first real grid line: `NOT CONSULTED ... (declared outage: none; nothing to verify)`; `verified stopped` and `UNREADABLE` not yet seen in production. Two faults of gx10-2's in results 234 (the unstubbed `make`; the discharged-when-not claim written at the decision).
