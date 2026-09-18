Query for every count below:
    SELECT count(*) FROM ledger WHERE source='perception' AND ts >= '<t0>' AND ts <= '<t1>'
    on file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro (ISO string cutoffs, no datetime('now'))

| phase | workload | window | perception state | rows in window | tok/s |
|---|---|---|---|---:|---:|
| arm1 | count | 03:13:54–03:14:08 | ON | 3 | 21.410 |
| arm1 | count | 03:14:14–03:14:28 | ON | 2 | 21.159 |
| arm1 | count | 03:14:33–03:14:47 | ON | 4 | 21.158 |
| arm1 | code | 03:15:32–03:15:43 | ON | 2 | 21.093 |
| arm1 | code | 03:15:54–03:16:05 | ON | 3 | 21.237 |
| arm1 | code | 03:16:14–03:16:25 | ON | 2 | 21.438 |
| arm1 | prose | 03:17:04–03:17:13 | ON | 0 | 20.941 |
| arm1 | prose | 03:17:24–03:17:32 | ON | 2 | 21.303 |
| arm1 | prose | 03:17:44–03:17:53 | ON | 1 | 21.306 |
| A | count | 03:48:02–03:48:14 | ON | 0 | 23.233 |
| A | count | 03:48:24–03:48:37 | ON | 0 | 23.084 |
| A | count | 03:48:44–03:48:57 | ON | 0 | 23.239 |
| A | code | 03:49:44–03:49:54 | ON | 1 | 23.191 |
| A | code | 03:50:03–03:50:13 | ON | 0 | 23.087 |
| A | code | 03:50:24–03:50:34 | ON | 1 | 23.075 |
| A | prose | 03:51:34–03:51:43 | ON | 2 | 20.957 |
| A | prose | 03:51:54–03:52:03 | ON | 5 | 20.842 |
| A | prose | 03:52:14–03:52:23 | ON | 0 | 21.082 |
| B | count | 03:53:14–03:53:26 | OFF | 0 | 24.835 |
| B | count | 03:53:34–03:53:46 | OFF | 0 | 24.807 |
| B | count | 03:53:54–03:54:06 | OFF | 0 | 24.509 |
| B | code | 03:54:54–03:55:04 | OFF | 0 | 23.661 |
| B | code | 03:55:14–03:55:24 | OFF | 0 | 23.621 |
| B | code | 03:55:32–03:55:42 | OFF | 0 | 23.628 |
| B | prose | 03:56:25–03:56:32 | OFF | 0 | 23.428 |
| B | prose | 03:56:44–03:56:52 | OFF | 0 | 23.527 |
| B | prose | 03:57:03–03:57:10 | OFF | 0 | 23.674 |
| C | count | 03:58:05–03:58:19 | ON | 3 | 20.161 |
| C | count | 03:58:24–03:58:39 | ON | 4 | 20.081 |
| C | count | 03:58:44–03:58:59 | ON | 2 | 20.059 |
| C | code | 03:59:44–03:59:56 | ON | 3 | 21.210 |
| C | code | 04:00:03–04:00:14 | ON | 2 | 21.114 |
| C | code | 04:00:24–04:00:36 | ON | 2 | 20.968 |
| C | prose | 04:01:14–04:01:23 | ON | 1 | 21.008 |
| C | prose | 04:01:34–04:01:43 | ON | 0 | 20.854 |
| C | prose | 04:01:54–04:02:03 | ON | 1 | 21.150 |
| D | count | 04:05:15–04:05:27 | OFF | 0 | 24.082 |
| D | count | 04:05:32–04:05:44 | OFF | 0 | 23.554 |
| D | count | 04:05:53–04:06:07 | ON | 5 | 20.471 |
| D | code | 04:06:54–04:07:06 | ON | 2 | 21.257 |
| D | code | 04:07:15–04:07:26 | ON | 0 | 21.119 |
| D | code | 04:07:34–04:07:46 | ON | 1 | 21.459 |
| D | prose | 04:08:24–04:08:33 | ON | 3 | 21.261 |
| D | prose | 04:08:44–04:08:53 | ON | 3 | 21.424 |
| D | prose | 04:09:03–04:09:12 | ON | 2 | 20.800 |
| E | count | 04:12:45–04:12:58 | ON | 4 | 21.604 |
| E | count | 04:13:02–04:13:16 | ON | 1 | 21.396 |
| E | count | 04:13:25–04:13:39 | ON | 1 | 21.185 |
| E | code | 04:14:15–04:14:26 | ON | 2 | 21.256 |
| E | code | 04:14:35–04:14:46 | ON | 2 | 20.981 |
| E | code | 04:14:55–04:15:06 | ON | 2 | 21.390 |
| E | prose | 04:15:45–04:15:53 | ON | 3 | 21.041 |
| E | prose | 04:16:03–04:16:12 | ON | 1 | 20.951 |
| E | prose | 04:16:25–04:16:33 | ON | 1 | 20.924 |

- runs with **0** perception rows in their window: n=19, tok/s 20.854–24.835, median 23.527
- runs with **>0** perception rows in their window: n=35, tok/s 20.059–23.191, median 21.159

- among perception-ON runs only, split at the median row count (2 rows):
  - quieter half: n=31, median 21.159 tok/s, range 20.059–23.239
  - busier half : n=12, median 21.184 tok/s, range 20.081–21.604
