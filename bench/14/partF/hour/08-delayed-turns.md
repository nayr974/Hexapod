# Any turn the loop delayed, over the idle hour

Window 2026-09-07T00:44:39Z .. 2026-09-07T01:44:39Z. Priority-1 Tier A calls: 32 appraiser, 4 history_summary. Turn calls: 49.

| turn call start | ttft ms | total ms | error | a priority-1 Tier A call in flight at the start? |
|---|---|---|---|---|
| 00:53:26.144 | 287 | 2419 | GeneratorExit | no |
| 00:53:29.336 | 595 | 4685 |  | no |
| 01:06:17.743 | 359 | 3272 | GeneratorExit | no |
| 01:06:22.126 | 776 | 1958 | CancelledError | no |
| 01:06:24.093 | - | 3336 | CancelledError | no |
| 01:06:27.442 | 4105 | 8023 | GeneratorExit | appraiser (2.4 s of overlap) |
| 01:06:37.474 | 4811 | 9354 | GeneratorExit | appraiser (0.1 s of overlap), appraiser (3.1 s of overlap), history_summary (2.2 s of overlap) |
| 01:06:50.423 | 1414 | 20348 |  | history_summary (1.4 s of overlap) |
| 01:31:40.309 | 346 | 2807 | CancelledError | no |
| 01:31:43.135 | 2317 | 4214 | GeneratorExit | no |
| 01:31:48.169 | 685 | 2171 |  | no |
| 01:31:54.625 | - | 1483 | CancelledError | no |
| 01:31:56.119 | - | 6205 | CancelledError | no |
| 01:32:02.354 | 3096 | 5968 | CancelledError | appraiser (3.1 s of overlap) |
| 01:32:08.362 | - | 1644 | CancelledError | appraiser (0.0 s of overlap) |
| 01:32:10.015 | 2065 | 7466 | GeneratorExit | no |
| 01:32:18.310 | 809 | 8839 | CancelledError | no |
| 01:32:27.192 | 4951 | 7980 | GeneratorExit | appraiser (2.7 s of overlap) |
| 01:32:38.091 | - | 3837 | CancelledError | no |
| 01:32:41.977 | 6842 | 10983 | GeneratorExit | appraiser (6.8 s of overlap) |
| 01:32:56.565 | 1384 | 8844 |  | history_summary (1.4 s of overlap) |
| 01:37:28.643 | 264 | 762 |  | no |
| 01:38:13.876 | 282 | 1458 | GeneratorExit | no |
| 01:38:16.101 | 571 | 1400 |  | no |
| 01:39:25.824 | 294 | 1656 | GeneratorExit | no |
| 01:39:28.248 | 570 | 6073 |  | no |
| 01:40:12.336 | 283 | 1848 | GeneratorExit | no |
| 01:40:14.954 | 604 | 4094 |  | no |
| 01:41:56.900 | 400 | 2722 | GeneratorExit | no |
| 01:42:00.391 | 761 | 4886 |  | no |
| 01:42:05.957 | 3296 | 12621 |  | no |
| 01:42:18.585 | 485 | 2227 | CancelledError | no |
| 01:42:20.865 | 1956 | 4843 | GeneratorExit | no |
| 01:42:29.170 | 1221 | 7184 |  | history_summary (1.2 s of overlap) |
| 01:42:41.623 | 3223 | 5114 |  | history_summary (3.2 s of overlap) |
| 01:42:59.390 | 791 | 1689 | GeneratorExit | appraiser (0.1 s of overlap), appraiser (0.6 s of overlap) |
| 01:43:04.783 | - | 243 | CancelledError | appraiser (0.0 s of overlap) |
| 01:43:05.031 | - | 1731 | CancelledError | appraiser (0.0 s of overlap) |
| 01:43:06.770 | 3040 | 3112 | CancelledError | appraiser (2.8 s of overlap) |
| 01:43:09.917 | 488 | 2702 | GeneratorExit | no |
| 01:43:13.390 | 837 | 1033 |  | no |
| 01:43:21.963 | 628 | 2149 | GeneratorExit | appraiser (0.6 s of overlap) |
| 01:43:25.447 | 3557 | 8521 |  | no |
| 01:43:39.458 | 3017 | 3632 | GeneratorExit | appraiser (0.1 s of overlap) |
| 01:43:44.197 | 645 | 6704 |  | no |
| 01:44:19.501 | 972 | 1392 | GeneratorExit | history_summary (1.0 s of overlap) |
| 01:44:22.549 | 3595 | 5115 | GeneratorExit | history_summary (0.2 s of overlap) |
| 01:44:28.907 | - | 7952 | CancelledError | no |
| 01:44:36.866 | 2357 | 3093 | GeneratorExit | appraiser (2.4 s of overlap) |

- turn calls whose pre-first-token window overlapped a priority-1 Tier A call: **19 of 49**
- turn TTFT ms (gateway rows, n=41): p50 809, min 264, max 6842

| turn calls | n | TTFT ms p50 | p90 | min | max |
|---|---|---|---|---|---|
| **with** a priority-1 Tier A call in flight before first token | 16 | **3017** | 4811 | 628 | 6842 |
| **without** | 25 | **571** | 2065 | 264 | 3557 |

- `consumer='turn'` call outcomes over the hour: {'GeneratorExit': 20, 'none': 15, 'CancelledError': 14}
  `GeneratorExit` / `CancelledError` are the stream being cancelled when the run was
  aborted -- the equal-priority coalescing of overlapping ambient speech, not a fault.
