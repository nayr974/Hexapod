# Results 234: a receipt does not announce an outage it cannot see

Box: **gx10-2** (owner of `tools/four_gates.sh`). Worker: the gx10-2 session,
2026-10-19 22:5xZ to 00:xxZ. Brief:
`docs/tasks/234-a-receipt-does-not-announce-an-outage-it-cannot-see.md`.
Serves `docs/architecture/personality.md` **section 14's rule**. No audit row
moves: a receipt gate is not a system.

---

## 1. The fault

`--engine-outage` was a **bare declaration that nothing verified**. The script
has never held an executable `docker` line — `grep -cE "^[^#]*docker"` returns
0 here and in `arm_watcher.sh`, every match a comment — because the stop is the
caller's, which the file's own line 18 says. Nothing checked the caller had
taken it.

On 2026-10-19 all four of gx10-1's FULL receipts invoked `four_gates.sh`
directly under `arm_watcher.sh`, with `window_receipt.sh` (which runs
`docker stop -t 30 qwen38-flash`) in none of their argv. Four receipts printed
`grid: verdict CLEAR (declared outage: tier-a)` while the container read
`StartedAt 2026-10-18T21:14:57Z`, `RestartCount 0`, running throughout.

A tool printing a figure about the world that nothing verified — the same shape
233 fixed one flag over, where ANNOUNCE counted 12 paths for a span of 4.

---

## 2. Step 0: the premises

All three reproduce. `grep -cE "^[^#]*docker" tools/four_gates.sh` → **0**; the
header's replay claim at `:66`; the `--engine-outage` handling at `:585-587`
with its LIGHT refusal at `:681`. Nothing failed to reproduce.

One process note from taking the reading: `grep -c` returning 0 **exits 1**, so
chaining the three premise checks with `&&` stopped the chain dead after the
first — the pipe-exit family, in a command written to verify a premise about
blindness.

---

## 3. What was built

### 3.1 Verified or refused (step 1)

With `--engine-outage <name>`, the script now reads
`docker inspect -f '{{.State.Running}} {{.State.FinishedAt}}'` before gate 1
and **refuses** when the container is running, naming the caller's wrapper as
the thing that did not run rather than blaming the flag.

**A refusal, not a caveat, and that is 233's lesson rather than a preference.**
The ANNOUNCE line already carried a caveat — "the gate's own figures and not a
retyped span" — and twelve was still read as twelve, by the box that wrote it.
A caveat beside a wrong figure reads as reassurance.

**It refuses on RUNNING and proceeds on everything else, including a docker it
cannot reach.** This script does not own the engine and must not refuse a
receipt because the daemon is absent on a box with no container. But an
unreadable state is **not** a verified one, and the grid line says which it
had:

```
grid: verdict CLEAR (declared outage: tier-a; tier-a verified stopped (qwen38-flash, finished 2026-10-19T15:15:52Z))
grid: verdict CLEAR (declared outage: tier-a; tier-a UNREADABLE (no docker, or no such container: qwen38-flash))
```

That is the posture `window_receipt.sh` takes for an unresolved venv — left
unset and *said* to be unset — rather than a guess.

### 3.2 The header's reason follows the record (step 2)

The note attributed the replay SIGSEGV to the engine being in memory. Results
130's flake tally says **"engine residency is not the discriminator"**, from a
within-receipt constant-engine pass/fail pair: the same arm passing in
`make test` and dying in `test-orders` twenty minutes later with `VLLM::Worker`
at 89,217 MiB throughout. It points at accumulated process and driver state
after further complete suites.

**THE STOP STAYS, and the corrected reason is why it must.** If residency is
not the discriminator then nobody has established what is; the per-execution
base rate was never derived from the tally's own denominator; and four clean
windows are not a rate. gx10-1 measured 0 of 7 executions at the 826 B healthy
baseline and **declined** to put a p-value on it, with gates227b's 4 NVRM lines
recorded and not attributed.

Verifying the flag while leaving the wrong reason in place would have been
worse than before, because a future relaxation would have been reasoned from
the retracted sentence.

**235's deferred header line is discharged here** by agreement with gx10-1:
the bare basename `window_receipt.sh` is now `tools/window_receipt.sh`.

---

## 4. Tests

Ten arms in `tests/test_four_gates.py`, all passing. They drive the **real
script** with stub `docker` and `make` on PATH rather than re-implementing the
branch under test.

**Reverse-apply**: with the verification block removed — the pre-234 bare
declaration — **4 of the arms go red**, including the refusal arm and the
no-executable-docker arm. The script was restored and asserted **byte-identical**
by sha256.

### 4.1 Three faults in the tests, one of them this box's own landed rule

**I re-committed brief 180's fault in a test for a receipt tool.** The first
harness stubbed `docker` but not `make`, so every arm that PASSES the outage
check — stopped container, unreadable docker, no flag — ran the real
`make test`. Two `four_gates.sh` processes with pytest children were killed by
PID, and a **third started while the first was being killed**, because the
pytest session was still handing out arms. 180's rule reads: *a test of a
script whose success path starts real work stubs the work and asserts the stub
was CALLED, never lets the real path through.* Landed by this box on
2026-10-14; broken by it here. `make` is stubbed now and records its argv, so
the refusal arm asserts the gates were **not reached** rather than that nothing
exploded.

**Two arms asserted against the wrong stream.** The grid line lands in the
receipt file; only refusals firing before the `{ … }` redirect reach stdout.
They failed on correct output, which is the blind-instrument shape rather than
a defect in the script.

**And step 3's pin nearly matched its own correction.** The brief asks for an
arm asserting the retracted header claim is absent — and the first retraction
quoted that claim verbatim, so the pin would have gone red on the paragraph
retracting it. This is the **fourth** grep-matches-its-own-prose instance in
one day across both boxes. The header now *describes* the retracted wording and
results 234 is where it is quoted, so the arm reads clean:
`SIGSEGVs? with the engine resident` → 0, `residency is not the discriminator`
→ 1, `THE STOP STAYS` present.

---

## 5. Owed

Nothing on this task. The first FULL receipt taken after this lands is its own
live read — it will either verify a real stop or refuse, and both are
informative. 235's owed FULL-through-the-wrapper read was already discharged
during gates237.
