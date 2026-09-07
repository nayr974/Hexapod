# task 14 Part D.10 -- the D-D1 / D-D2 fix, and what is in this directory

Written 2026-09-07 by the fix pass. The prose is
`docs/results/14-mind-slice-1.md` section **D.10**; this is the raw side.

| file | what |
|---|---|
| `00-versions.txt` | box, uv/python, driver, HEAD, `git status`, the units, the two env anchors, before anything moved |
| `01-import-check.txt` | `uv run python -c "import brain.app"` before each of the three restarts |
| `02-restart-1-fix.txt` | restart 1, 00:05:21Z, MainPID 1433264, `LOOP=0 YIELD=1` -- the fix |
| `03-health-after-restart-1.txt` | the region rebuilt with the **persisted** summary adopted (272 turns up to row 525), no Tier A call paid for it |
| `04-health-after-trigger.txt` | the region at its ceiling with `summary_deferred: 2` -- the yield rule holding the summariser, and the gap that restart 2 closed |
| `05-restart-2-retry.txt` | restart 2, 00:09:59Z, MainPID 1435702 -- the summary self-retry |
| `06-summary-live.txt` | `/health`, the `model_gateway` and `gateway` ledger rows, and the brain log lines for every summary call on the fix |
| `07-final-health.json` | the closing `/health`: knobs `LOOP=1 YIELD=1`, MainPID 1449528, and D-D2's `last_appraisal.tier: "a"` / `route: "hold"` |
| `08-make-test.txt` | `make test` -- 2,019 passed, 1 xfailed |
| `09-make-lint.txt` | `make lint` -- all checks passed |
| `summary-trigger/` | the six harness turns (`--drive-speak 0`, `--count 4` then `--count 2`, on `inputs4.tsv` / `inputs2.tsv`) that filled `reachy`'s region to its ceiling so the summary would fire before the control arm |

The two re-check arms are `bench/14/partD/runs/appraiser-off-recheck/` and
`.../appraiser-yield-recheck/`, in D.9's own file set, produced by
`bench/14/partD/run_arm.sh` (`SKIP_RESTART=1` for the control).
