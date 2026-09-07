# Part F.6, ten turns: any turn the loop delayed (f6-abort)

Window 2026-09-07T02:39:28Z .. 2026-09-07T02:44:18Z. Priority-1 Tier A calls: 2 appraiser, 7 history_summary. Turn calls: 33.

| turn call start | ttft ms | total ms | error | a priority-1 Tier A call in flight at the start? |
|---|---|---|---|---|
| 02:39:30.332 | 958 | 4308 |  | history_summary (1.0 s of overlap, aborted) |
| 02:39:34.674 | 978 | 2825 | GeneratorExit | no |
| 02:39:41.499 | 478 | 1582 |  | no |
| 02:39:43.128 | 515 | 1631 | GeneratorExit | no |
| 02:39:45.569 | - | 402 | CancelledError | no |
| 02:39:45.978 | 2112 | 5188 | GeneratorExit | history_summary (1.3 s of overlap, aborted) |
| 02:39:54.059 | 1089 | 5245 | GeneratorExit | no |
| 02:40:02.890 | 1424 | 6170 |  | history_summary (1.4 s of overlap, aborted) |
| 02:40:09.107 | 1260 | 2832 | GeneratorExit | no |
| 02:40:15.941 | 1274 | 2873 |  | no |
| 02:40:37.407 | 635 | 1262 | GeneratorExit | history_summary (0.0 s of overlap, aborted), appraiser (0.0 s of overlap, aborted) |
| 02:40:39.489 | 970 | 9152 |  | no |
| 02:40:48.677 | 658 | 2503 | GeneratorExit | no |
| 02:40:51.987 | 1292 | 10032 |  | no |
| 02:41:02.056 | 1539 | 2948 | GeneratorExit | no |
| 02:41:09.006 | 1430 | 11447 |  | no |
| 02:41:25.379 | 1747 | 4694 | GeneratorExit | no |
| 02:41:31.876 | 1765 | 7611 |  | no |
| 02:41:39.531 | 1872 | 5527 | GeneratorExit | no |
| 02:41:46.912 | 1841 | 9918 |  | no |
| 02:42:04.035 | 2037 | 7281 | GeneratorExit | no |
| 02:42:12.244 | 1715 | 9433 |  | no |
| 02:42:21.714 | 1773 | 4394 | GeneratorExit | no |
| 02:42:30.109 | 1993 | 7153 |  | history_summary (2.0 s of overlap, aborted), appraiser (2.0 s of overlap, aborted) |
| 02:42:37.303 | 1521 | 2362 | GeneratorExit | no |
| 02:42:40.471 | 1953 | 9748 |  | no |
| 02:42:50.264 | 2111 | 5410 | GeneratorExit | no |
| 02:42:57.317 | 1915 | 18030 |  | no |
| 02:43:27.199 | 2068 | 3392 | GeneratorExit | no |
| 02:43:31.398 | - | 1771 | CancelledError | no |
| 02:43:33.203 | 2961 | 3351 | GeneratorExit | no |
| 02:43:40.556 | 189 | 9447 |  | no |
| 02:43:50.073 | 1653 | 3478 | GeneratorExit | history_summary (0.3 s of overlap, aborted) |

- turn calls whose pre-first-token window overlapped a priority-1 Tier A call: **6 of 31** (of those that got a first token)

| turn calls | n | TTFT ms p50 | p90 | min | max |
|---|---|---|---|---|---|
| **with** a priority-1 Tier A call in flight before first token | **6** | **1424** | 1993 | 635 | 2112 |
| **without** | **25** | **1539** | 2068 | 189 | 2961 |

## The aborts

- `model_gateway` rows with `error = "AmbientAborted"` in the window: **9**

| at | consumer | method | tier/prio | ran for (ms) | message |
|---|---|---|---|---|---|
| 02:39:24.247 | `history_summary` | complete | a/1 | 7561 | tier a: history_summary is ambient (priority 1) and was aborted_for_voice (voice:reachy) after 7.561s |
| 02:39:46.812 | `history_summary` | complete | a/1 | 5253 | tier a: history_summary is ambient (priority 1) and was aborted_for_voice (voice:reachy) after 5.253s |
| 02:39:57.066 | `history_summary` | complete | a/1 | 7448 | tier a: history_summary is ambient (priority 1) and was aborted_for_voice (voice:reachy) after 7.448s |
| 02:40:29.521 | `history_summary` | complete | a/1 | 7890 | tier a: history_summary is ambient (priority 1) and was aborted_for_voice (voice:reachy) after 7.890s |
| 02:40:29.599 | `appraiser` | complete_json | a/1 | 7811 | tier a: appraiser is ambient (priority 1) and was aborted_for_voice (voice:reachy) after 7.811s |
| 02:42:02.425 | `history_summary` | complete | a/1 | 1583 | tier a: history_summary is ambient (priority 1) and was aborted_for_voice (voice:reachy) after 1.583s |
| 02:42:29.015 | `history_summary` | complete | a/1 | 7186 | tier a: history_summary is ambient (priority 1) and was aborted_for_voice (voice:reachy) after 7.186s |
| 02:42:29.620 | `appraiser` | complete_json | a/1 | 6582 | tier a: appraiser is ambient (priority 1) and was aborted_for_voice (voice:reachy) after 6.582s |
| 02:43:51.240 | `history_summary` | complete | a/1 | 333 | tier a: history_summary is ambient (priority 1) and was aborted_for_voice (voice:reachy) after 0.333s |

## Every priority-1 Tier A call in the window, in order

| at | consumer | ran (ms) | error | completion tokens |
|---|---|---|---|---|
| 02:39:24.247 | `history_summary` | 7561 | AmbientAborted | None |
| 02:39:46.812 | `history_summary` | 5253 | AmbientAborted | None |
| 02:39:57.066 | `history_summary` | 7448 | AmbientAborted | None |
| 02:40:29.521 | `history_summary` | 7890 | AmbientAborted | None |
| 02:40:29.599 | `appraiser` | 7811 | AmbientAborted | None |
| 02:42:02.425 | `history_summary` | 1583 | AmbientAborted | None |
| 02:42:29.015 | `history_summary` | 7186 | AmbientAborted | None |
| 02:42:29.620 | `appraiser` | 6582 | AmbientAborted | None |
| 02:43:51.240 | `history_summary` | 333 | AmbientAborted | None |

## The counters, before and after

| key | before | after |
|---|---|---|
| `mind.counters.aborted_for_voice` | 0 | 2 |
| `mind.counters.appraised` | 0 | 0 |
| `mind.counters.unreachable` | 0 | 0 |
| `mind.counters.ticks` | 4 | 6 |
| `mind.counters.held` | 0 | 0 |
| `mind.hold.aborted` | 0 | 11 |
| `mind.hold.aborted_by` | {} | {"gateway:history_summary": 7, "gateway:appraiser": 2, "mind_appraise:in-flight": 2} |
| `mind.hold.held_count` | 6 | 60 |
| `mind.hold.holds` | 10 | 29 |
| `mind.hold.releases` | 10 | 28 |
| `ambient.aborts` | {} | {"history_summary": 7, "appraiser": 2} |
| `ambient.in_flight` | [] | [] |
| `history.summaries` | 0 | 0 |
| `history.summary_failures` | 0 | 0 |
| `history.summary_deferred` | 0 | 52 |
| `history.blocks` | 8 | 8 |
| `history.summary_verbatim` | [] | [] |
