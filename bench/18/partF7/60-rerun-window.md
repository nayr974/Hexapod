# The re-run window for 2026-09-06, 2026-09-07T09:34-09:40Z

Derived from `jobs` (the three stamps' `after_guards`), `ledger` (the scheduler
and model_gateway rows) and `brain.log` lines 71561-71800, all read through a
`mode=ro` handle. Task 18, Part F.8.

brain            MainPID 2622080, ActiveEnterTimestamp 2026-09-07 09:34:21 UTC
resume armed     2026-09-07T09:34:22.332Z for +90 s -> fired 09:35:52.334Z
resume outcome   nightly_resume success in 126,713.3 ms (09:35:52.334 -> 09:37:59.048Z)
once window      nightly_once 09:40:00.001 -> 09:40:00.003Z, success in 2 ms, 18/18 skipped
cron window      next fire 2026-09-08T01:45:00-07:00, untouched
faculties        3 run (becoming, mood_integrate, episodic), 15 skipped by the resume guard

| faculty | start Z | end Z | ms | cap s | t/o | tier/pri | calls | prompt | cached | completion | outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|
| becoming | 09:35:52.335 | 09:36:57.735 | 65,400.2 | 900 | no | a/2 | 1 | 52,083 | 51,744 | 649 | ok true, action comprehend, deadline_s 326.9, 8 fields |
| mood_integrate | 09:36:57.930 | 09:37:02.819 | 4,889.3 | 900 | no | a/2 | 1 | 222 | 0 | 43 | ok true, day_offset_v -0.1, day_offset_a +0.05 |
| episodic | 09:36:57.931 | 09:37:58.935 | 61,003.6 | 900 | no | a/2 | 2 | 832 | 0 | 652 | ok true, beats 13, salience 1.0, marks 8, threads 5, merged identity-fracture |

totals           wall 126.7 s; 4 model calls, all Tier A priority 2, component nightly;
                 prompt 53,137 (cached 51,744), completion 1,344; 0 timeouts, 0 holds, 0 errors
peak concurrency 2 (mood_integrate || episodic, 09:36:57.931 -> 09:37:02.819)
