# Results 207: the quiet flag lives in one place

Box: **gx10-2**. Worker: the gx10-2 session, 2026-10-20 05:0xZ to 06:xxZ.
Brief: `docs/tasks/207-the-quiet-flag-lives-in-one-place.md`.
**Serves: none** — test infrastructure, no behaviour of the robot, so no
`personality.md` row moves.

---

## 1. The change, and the proof the gates' logs are unchanged

`pyproject.toml:55` becomes `addopts = "-p no:cacheprovider --import-mode=importlib"`,
and every pytest invocation states its own verbosity:

| site | before | after |
|---|---|---|
| `Makefile:69` `test` | implicit `-q` | `-q` |
| `Makefile:71` `test`'s replay gate | implicit `-q` | `-q` |
| `Makefile:75` `test-live` | implicit `-q` | `-q` |
| `Makefile:78` `test-overlay` | implicit `-q` | `-q` |
| `Makefile:151` `test-orders`' replay gate | implicit `-q` | `-q` |
| `Makefile:254` `test-clock` | implicit + explicit = **`-qq`** | **`-q -q`** |
| `tools/test_orders.py:174` | implicit `-q` | `-q` |

**Step 1's diff, driven rather than asserted.** The same selection run with the
old configuration (`addopts` carrying `-q`, the caller carrying none) and the
new one (`addopts` empty of it, the caller carrying `-q`):

```
3c3
< 19 passed in 0.36s
---
> 19 passed in 0.34s
```

One line differs and it is the wall clock. The gates' logs keep the shape they
have today, which is what the brief asks the diff to show.

---

## 2. Step 2: the readers that parse pytest output

Read one by one rather than swept.

* **`tools/pytest_clock_shift.py`'s `check()`** — unchanged, and the reason is
  §3.
* **`tools/test_orders.py`** — **CHANGED.** It builds its own command at
  `:174` (`[uv, "run", "pytest", "-p", PLUGIN]`) with no `-q`, so it inherited
  the flag from `addopts`. Emptying `addopts` without touching it would have
  run every order at full verbosity and changed the log its own per-order
  counts are read from. Found by reading the caller, not by a red.
* **`tools/four_gates.sh`** — unchanged. It invokes no pytest; it calls `make`,
  and its census and verdict read the logs `make` produces.
* **`tools/push_gate.sh`** — unchanged, same reason (its union test calls
  `make`).
* **The nightly's reader** — unchanged; it does not parse pytest output.

---

## 3. The finding: `test-clock` was already running at `-qq`

It passed `-q` on top of `addopts`' `-q`, so the one gate in the tree that
genuinely wants verbosity -2 was getting it **by accident**. The Makefile's own
note records the consequence it was measured against:

> at this repo's verbosity (`addopts` already carries `-q`, so the `-q` below
> is the SECOND one) … At verbosity -2 pytest prints no stats line, so the
> log's last line was the LAST OF THE FIVE EXPECTED `FAILED` LINES

`check()` collects ids from lines starting `FAILED `/`ERROR ` at column 0, and
that behaviour was **measured at `-qq`**. Silently dropping the gate to `-q`
would have changed what the parser sees for no stated reason.

So it now reads `-q -q` explicitly. **207 is about making the verbosity
readable at the call site, not about changing it** — and the one call that
wants the doubling is exactly the one that must say so.

---

## 4. Tests

Three arms in `tests/test_four_gates.py`:

* `test_ADDOPTS_CARRIES_NO_QUIET_FLAG` — reads the **parsed** config via
  `tomllib` rather than grepping the file, so a `-q` arriving through any other
  key is caught too. This is the arm that stops the flag coming back silently.
* `test_EVERY_PYTEST_CALL_IN_THE_MAKEFILE_STATES_ITS_OWN_VERBOSITY` — every
  invocation carries `-q` (or is a continuation), and `--tb=line`'s call
  carries `-q -q`.
* `test_THE_TWO_QUIET_FORMS_DIFFER_ON_THIS_TREE` — **driven, not asserted from
  the docs**, because the entire fault family was people reasoning about what a
  flag does: `-q` prints `19 tests collected`, `-qq` prints nothing.

### 4.1 Three loose filters in a row, in the arm written to pin a flag

The Makefile arm went red twice, both times on my own filter rather than on the
Makefile:

1. `"run" in ln and "pytest" in ln` matched
   `$(UV) run python tools/pytest_clock_shift.py --check` — a line that runs a
   **tool whose filename contains "pytest"**.
2. `"--tb=line" in ln` matched the **comments about** `--tb=line` and an
   `echo`, so `clock[0]` was prose.

That is the grep-matches-its-own-prose family for the **fifth** time in two
days across both boxes and the fourth by this box today, after 234's retraction
pin, 226's flipped consumer pin, and two `pgrep` self-matches. Every one was
caught by the arm going red, none by care — which is the same conclusion both
boxes reached at midnight after six wrong instrument readings in forty minutes:
**the second reading catches these; the first never does.**

---

## 4.2 gates207 went RED first, and all three reds were PINS, not defects

`sum-of-exits 6 over 5 gates: lint 0 test 2 test-overlay 0 test-orders 2
test-clock 2`. Three failures, none in the robot's code:

1. **`test_THE_LIVE_SET_IS_DESELECTED_BY_NAME_IN_BOTH_MODES`** pinned the
   literal `pytest -m live --live`, which 207 changed to `pytest -q -m live
   --live`. Re-pinned on the two tokens that carry the MEANING -- the marker
   and the opt-in -- so the next flag added there does not red an arm about
   which SET runs.
2. **Two of 234's arms** drove `four_gates.sh` to completion and went red in
   all three shuffled orders while passing in `make test`. The script REFUSES
   beside a foreign pytest by design (the 2026-10-02 void rule), and inside
   `test-orders` the suite IS that pytest. **The script's census working, not
   a defect.**

**And the first two attempts to fix (2) were worse than the problem**, which
is the part worth keeping:

* A `skipif(_other_pytest_running())` guard would have made the arms run
  **nowhere** -- `make test` is also a pytest -- which is the
  `test_perception_sev.py` shape, 34 tests hidden from every green by a
  module-level skip. The guard also matched this process's own `uv run pytest`
  wrapper: the self-match fault, twice more tonight.
* Deleting the two arms left a decorator **orphaned onto the next function**, a
  dangling `NameError` at collection. Text surgery on a test file, caught by
  the collector.
* The replacement source-shape arm then sliced to EOF, because its terminator
  string is not in `four_gates.sh`, and counted an `exit 2` from another
  branch -- an unbounded window inside the arm's own denominator.

The refusal -- the only outcome that matters for safety and the only
deterministic one, since it exits before any census -- keeps its behavioural
arm. The proceed paths are pinned on the source, bounded at both ends, and
their live evidence is gates234's own receipt line: `(declared outage: none;
nothing to verify)`.

## 5. The two CLAUDE.md entries this closes

Both are left as history and named here as closed by this landing:

* **2026-10-14** — a replay of a red test-orders seed demanded the summary
  count line, found it absent, believed the absence, and reported a reaped run
  to the other box before retracting it, over two complete byte-identical logs.
* **2026-10-15** — `pytest --collect-only -q` read **0 collected** on both
  sides of a comparison and reconciled to a tidy `+0`.

And a third, which happened **during the task that fixes it**: on 2026-10-19
this box ran the whole tree before committing 238 — the extra run added because
226's receipt had gone red — with `pytest -q`, got exit 0 and **no count**, and
let the receipt be the instrument instead. The fix's own author hit the fault
hours before landing the fix.

---

## 6. Owed

Nothing. The receipt is the proof for step 2: every reader that parses pytest
output runs inside it, so a reliance on the implicit flag would surface as a
red gate rather than as a claim in this file.
