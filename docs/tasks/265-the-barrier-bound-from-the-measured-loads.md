# 265: the engine barrier's bound is set from the measured loads, not inherited

Box: gx10-1 (`deploy/`, the brain unit). Results:
`docs/results/265-the-barrier-bound-from-the-measured-loads.md`. `deploy/` is
the brief's say-so. Receipt by the classifier, mode as it falls, the reason
line quoted in results; a changed unit or script is a publish with `make
units-install` or its no-op in the step line; `-m "not live"` in any test
command. **Serves `docs/architecture/personality.md` section 12** (the body
plan's boot: the brain waits for its engines); no row moves.

## Why

Results 243's 2.7 to 2.14 parts (gx10-1, 2026-10-24): the barrier cycles at
603.6 s and the worst measured cold load is 554.7 s over five loads (tonight's
507.2 s), an 8.8% margin, with none of the five under load or after an NVMe
eviction; a 9% slower load costs the robot one extra restart cycle of ten
minutes. The bound was inherited, not derived.

## Steps

1. The population: every engine cold load in the record (serve line minus
   container start, or the engine's own first-request stamp, one definition
   named), from `bench/`, `docs/results/` and the engine log by a narrow grep,
   each with its date, tree and whether the box was loaded; the command
   published, never a description. Distinguish cold loads from warm restarts.
2. The bound: proposed from that distribution with a stated rule (for example
   the maximum plus the spread, or a quantile, written before the figure), and
   the unit's `TimeoutStartUSec` re-derived from three probes at the new bound
   so the unit never times out inside a legitimate load. If the population is
   too small to set a rule on (state the n), the result is the rule and the
   schedule that fills it, and the bound is left as it is.
3. Apply it in `deploy/` with the per-probe ceiling untouched (243's pin), the
   test for the bound reading the script's value, and the step line naming
   `make units-install` (applies on gx10-1; a no-op is said so) and the running
   unit's `TimeoutStartUSec` from `systemctl --user show` after.
4. Results: the population table with its command, the rule, the bound before
   and after, the unit settings before and after, the receipt reason line; no
   engine stop is needed for any of it.

Constraints: no docker exec, no Pi, no other box; the engine is not stopped;
counts and field names by default (decision 107); report once at DONE in the
fixed shape.
