# bench/30/gx10-1

Task 30 raw output and scripts for `gx10-1`.

## `null_run_report.py`

Part B.3's reporting query, as a reusable read-only script. Stdlib only, so it
runs on the box's `python3` as well as under `uv run`. It opens the store
`file:...?mode=ro` and issues nothing but SELECTs; a write probe in
`--self-check` proves the connection refuses to write.

It produces, for a window of UTC days:

1. null-run turns broken down by gate and by gate-and-reason, then the rows
   themselves — a count is not evidence, the list is;
2. aborted runs broken down by `why`, split by whether the run had streamed;
3. the ten shortest transcripts that WERE answered against the ten longest that
   were NOT (the not-answered side by length only: a dropped turn persists no
   `turns` row, so the words were never stored);
4. coverage — null-run `turn_marks` rows that no `turn_null_run` row explains.

```
python3 bench/30/gx10-1/null_run_report.py --self-check
python3 bench/30/gx10-1/null_run_report.py --day 2026-09-12
python3 bench/30/gx10-1/null_run_report.py --since 2026-09-06 --until 2026-09-12
python3 bench/30/gx10-1/null_run_report.py --day 2026-09-12 --format json
```

## What has NOT been run

Part B's report is for the first **live day** after the brain picks up this
code. The script has been exercised only two ways:

* `--self-check` against the live store, read-only (output in
  `self-check-2026-09-11.txt`); and
* the full report against a **synthetic** store built in a temporary directory
  by the tests' own fixtures, to prove every section renders.

No breakdown of live data is recorded here as a result, because on 2026-09-11
the store holds zero `turn_null_run` and zero `run_aborted` rows: the writers
landed after the day's traffic, and the brain has not been restarted (it is
serving Ryan's robot). The numbers come on the live day, with their commands.
