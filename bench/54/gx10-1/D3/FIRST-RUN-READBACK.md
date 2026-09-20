# The first run's raw JSON was overwritten, and this is what stands in its place

**This file is a READBACK, not a record.** The distinction is the point: the
lines below were printed by a reader of `D3-raw.json` **while that file still
held the first run**, and are quoted here from the session transcript. They are
not the file, and nothing here was reconstructed from memory or recomputed
after the fact. The surviving primary artefact for the first run is
`D3-run.log`, the harness's own stdout, which is committed beside this file.

## What happened

`collide54.py --rerun=52,60,68` was started at 2026-09-20T21:54Z. Its `OUT`
rebinding (to `D3-rerun.json`) sat beside the trial-order construction, which
runs **after** the clear-air baseline block -- so the re-run's three baseline
dumps went to `D3-raw.json` and truncated the first run's twelve rows at about
21:55Z. The bug is fixed in the committed harness (the rebinding now happens
where `OUT` is defined, before anything is written, with the incident in the
comment). What `D3-raw.json` held afterwards -- the re-run's
preamble and its three baselines, nothing of the first run -- is kept under the
name `D3-raw-OVERWRITTEN-see-FIRST-RUN-READBACK.json` so that no reader mistakes
it for the first run's raw file. The same rows are in `D3-rerun.json` anyway.

**What was lost:** the first run's per-row JSON -- poller samples, state-file
snapshots per trial, the probe's usage block, the full `sev_aborted` rows.
**What survives:** every headline number and every detector reading, in
`D3-run.log` (one line per trial, carrying probe delay, the POST / send-
completion / onset offsets, the describe's call time, the abort and hold flags,
`mm_cache_hits`/`mm_cache_queries`, `ptc_excess`, the three `_count` deltas,
the TTFT count delta, the free-gap counter before and after, and the intruding-
turn check), plus the two readbacks below.

## Readback 1 -- the abort rows' detectors, read from `D3-raw.json` at 21:52Z

    i  clip            probe     mmq mmh cnt        ptc_exc maxrun first_run@ settle  lead   live_sev_rows
    0  off004-f8.mp4   1315.3    1   0   [1,1,1]    0       1.0    1.4452     4.2ms   0.3026  1
    2  off012-f8.mp4   1102.6    2   0   [1,1,1]    0       1.0    1.2321     4.5ms   0.3015  1
    4  off020-f8.mp4   1311.4    1   0   [2,2,2]    15200   2.0    1.4527     4.5ms   0.3033  1
    6  off028-f8.mp4   1274.2    1   0   [1,1,1]    0       1.0    1.4124     5.4ms   0.3011  0
    8  off036-f8.mp4   1297.2    1   0   [1,1,1]    0       1.0    1.434      6.2ms   0.3009  0
    10 off044-f8.mp4   1279.5    2   0   [1,1,1]    0       1.0    1.4248     5.7ms   0.3025  1

    sev_aborted rows (bench's own SEV instance), elapsed against SEND COMPLETION:
    i=0   301.877 ms  post_admission  onset_to_read 1.179 ms
    i=2   302.671 ms  post_admission  onset_to_read 4.027 ms
    i=4   352.293 ms  post_admission  onset_to_read 50.924 ms
    i=6   303.105 ms  post_admission  onset_to_read 3.591 ms
    i=8   301.860 ms  post_admission  onset_to_read 2.149 ms
    i=10  302.203 ms  post_admission  onset_to_read 1.521 ms

## Readback 2 -- the LIVE SEV's rows inside the trial windows, same read

    i=0  abort off004  sev_held    where=assemble  onset.busy=True  21:44:38.439Z
    i=2  abort off012  sev_aborted regime=post_admission           21:44:45.040Z
    i=3  hold  off012  sev_held    where=assemble                   21:44:51.136Z
    i=4  abort off020  sev_held    where=assemble                   21:44:57.187Z
    i=5  hold  off020  sev_held    where=assemble                   21:45:03.152Z
    i=7  hold  off028  sev_held    where=assemble                   21:45:09.312Z
    i=9  hold  off036  sev_aborted regime=post_admission           21:45:17.395Z
    i=10 abort off044  sev_aborted regime=admission                21:45:22.655Z

Those are the ROBOT's own rows, from `~/.local/share/hexapod/hexapod.db`,
written by the live perception process because this bench published the onset.
They are still in that database and are re-queried in the results; unlike the
first run's JSON, they were never this harness's to lose.
