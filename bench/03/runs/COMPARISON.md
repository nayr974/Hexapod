| run | started -> ended (ISO, box clock = UTC) | client |
|---|---|---|
| `r0-control` | 2026-09-04T23:19:01.181+00:00 -> 2026-09-04T23:49:01.194+00:00 (1800 s) | `--priority-mode send --duration 1800 --floor-deadline 30` (no tier-b flags) |
| `r1-floor-only-b` | 2026-09-04T23:50:03.228+00:00 -> 2026-09-05T00:20:03.245+00:00 (1800 s) | `--priority-mode send --duration 1800 --floor-deadline 30`, --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-a |
| `r2-decimated` | 2026-09-05T00:27:15.199+00:00 -> 2026-09-05T00:57:15.235+00:00 (1800 s) | `--priority-mode send --duration 1800 --floor-deadline 30`, --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b |
| `r3-short-replies` | 2026-09-05T00:58:21.308+00:00 -> 2026-09-05T01:28:21.329+00:00 (1800 s) | `--priority-mode send --duration 1800 --floor-deadline 30`, --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b |
| `r4-aligned` | 2026-09-05T01:31:04.124+00:00 -> 2026-09-05T01:41:04.147+00:00 (600 s) | `--priority-mode send --duration 600 --floor-deadline 30`, --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b |
| `r5-aligned-tail-500` | 2026-09-05T01:42:10.228+00:00 -> 2026-09-05T01:52:10.252+00:00 (600 s) | `--priority-mode send --duration 600 --floor-deadline 30`, --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b |
| `r6-combined` | 2026-09-05T01:53:16.380+00:00 -> 2026-09-05T02:23:16.397+00:00 (1800 s) | `--priority-mode send --duration 1800 --floor-deadline 30`, --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-a |
| `r7-batched-8192` | 2026-09-05T02:44:20.034+00:00 -> 2026-09-05T03:14:20.054+00:00 (1800 s) | `--priority-mode send --duration 1800 --floor-deadline 30`, --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-a |
| `r8-no-spec` | 2026-09-05T03:21:22.217+00:00 -> 2026-09-05T03:31:22.237+00:00 (600 s) | `--priority-mode send --duration 600 --floor-deadline 30`, --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-a |
| `r9-dflash2` | 2026-09-05T03:37:52.113+00:00 -> 2026-09-05T03:47:52.127+00:00 (600 s) | `--priority-mode send --duration 600 --floor-deadline 30`, --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-a |

### One row per run

| run | routing<br>i/a/s/f | periods<br>a/s/f (s) | caps<br>a/s | tail | align | inter TTFT<br>p50 (s) | inter TTFT<br>p95 (s) | inter decode<br>p50 (tok/s) | uncached<br>p50 (tok) | floor TTFT<br>p95 (s) | floor miss<br>at 1.0 s | ambient TTFT<br>p50 (s) | scene TTFT<br>p50 (s) | Tier B<br>in flight (%) | GPU power<br>mean / p90 (W) | MemAvail<br>min (GiB) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `r0-control` | A/A/A/A | 10 / 20 / 30 | 60 / 80 | 1500 | off | 3.104 | 4.322 | 13.57 | 4125 | 2.480 | 58 / 58 (100.0 %) | 1.694 [tier-a] | 1.917 [tier-a] | n/a | 30.1 / 67.9 | 27.2 |
| `r1-floor-only-b` | A/A/A/B | 10 / 20 / 30 | 60 / 80 | 1500 | off | 3.523 | 4.576 | 15.15 | 4125 | 0.377 | 0 / 58 (0.0 %) | 1.700 [tier-a] | 1.919 [tier-a] | 2.0 | 30.0 / 66.8 | 27.6 |
| `r2-decimated` | A/B/B/B | 30 / 60 / 30 | 60 / 80 | 1500 | off | 4.694 | 4.914 | 12.22 | 4125 | 0.437 | 0 / 58 (0.0 %) | 0.672 [tier-b] | 0.718 [tier-b] | 23.1 | 18.6 / 45.7 | 27.5 |
| `r3-short-replies` | A/B/B/B | 10 / 20 / 30 | 24 / 40 | 1500 | off | 4.404 | 4.938 | 17.83 | 4124 | 0.576 | 0 / 58 (0.0 %) | 0.346 [tier-b] | 0.353 [tier-b] | 25.6 | 20.7 / 46.1 | 27.7 |
| `r4-aligned` | A/B/B/B | 10 / 20 / 30 | 60 / 80 | 1500 | 1600 (13630 -> 14400 tok) | 3.764 | 3.790 | 10.81 | 3288 | 0.572 | 0 / 18 (0.0 %) | 0.347 [tier-b] | 0.351 [tier-b] | 43.5 | 21.6 / 46.0 | 27.8 |
| `r5-aligned-tail-500` | A/B/B/B | 10 / 20 / 30 | 60 / 80 | 500 | 1600 (13630 -> 14400 tok) | 2.575 | 2.616 | 9.15 | 2210 | 0.548 | 0 / 18 (0.0 %) | 0.344 [tier-b] | 0.357 [tier-b] | 41.3 | 20.1 / 36.8 | 27.9 |
| `r6-combined` | A/A/A/B | 10 / 20 / 30 | 60 / 80 | 500 | 1600 (13630 -> 14400 tok) | 2.214 | 3.530 | 12.26 | 2214 | 0.377 | 0 / 58 (0.0 %) | 1.702 [tier-a] | 1.922 [tier-a] | 2.0 | 27.4 / 59.0 | 27.8 |
| `r7-batched-8192` | A/A/A/B | 10 / 20 / 30 | 60 / 80 | 500 | 1600 (13630 -> 14400 tok) | 3.053 | 3.662 | 13.59 | 2214 | 0.241 | 0 / 58 (0.0 %) | 1.853 [tier-a] | 2.097 [tier-a] | 1.8 | 27.2 / 55.4 | 26.8 |
| `r8-no-spec` | A/A/A/B | 10 / 20 / 30 | 60 / 80 | 500 | 1600 (13630 -> 14400 tok) | 1.013 | 1.570 | 9.24 | 898 | 0.229 | 0 / 18 (0.0 %) | 1.346 [tier-a] | 1.396 [tier-a] | 1.6 | 25.2 / 51.4 | 28.8 |
| `r9-dflash2` | A/A/A/B | 10 / 20 / 30 | 60 / 80 | 500 | 1600 (13630 -> 14400 tok) | 3.425 | 4.259 | 14.88 | 3474 | 0.230 | 0 / 18 (0.0 %) | 2.107 [tier-a] | 2.240 [tier-a] | 1.4 | 26.3 / 60.9 | 26.6 |

### Every metric, one run per column

| metric | r0-control | r1-floor-only-b | r2-decimated | r3-short-replies | r4-aligned | r5-aligned-tail-500 | r6-combined | r7-batched-8192 | r8-no-spec | r9-dflash2 |
|---|---|---|---|---|---|---|---|---|---|---|
| routing (interactive / ambient / scene / floor) | tier-a / tier-a / tier-a / tier-a | tier-a / tier-a / tier-a / tier-b | tier-a / tier-b / tier-b / tier-b | tier-a / tier-b / tier-b / tier-b | tier-a / tier-b / tier-b / tier-b | tier-a / tier-b / tier-b / tier-b | tier-a / tier-a / tier-a / tier-b | tier-a / tier-a / tier-a / tier-b | tier-a / tier-a / tier-a / tier-b | tier-a / tier-a / tier-a / tier-b |
| routing, short | A/A/A/A | A/A/A/B | A/B/B/B | A/B/B/B | A/B/B/B | A/B/B/B | A/A/A/B | A/A/A/B | A/A/A/B | A/A/A/B |
| periods, ambient / scene / floor (s) | 10 / 20 / 30 | 10 / 20 / 30 | 30 / 60 / 30 | 10 / 20 / 30 | 10 / 20 / 30 | 10 / 20 / 30 | 10 / 20 / 30 | 10 / 20 / 30 | 10 / 20 / 30 | 10 / 20 / 30 |
| reply caps, ambient / scene (tok) | 60 / 80 | 60 / 80 | 60 / 80 | 24 / 40 | 60 / 80 | 60 / 80 | 60 / 80 | 60 / 80 | 60 / 80 | 60 / 80 |
| interactive tail (tok) | 1500 | 1500 | 1500 | 1500 | 1500 | 500 | 500 | 500 | 500 | 500 |
| --align-prefix | off | off | off | off | 1600 (13630 -> 14400 tok) | 1600 (13630 -> 14400 tok) | 1600 (13630 -> 14400 tok) | 1600 (13630 -> 14400 tok) | 1600 (13630 -> 14400 tok) | 1600 (13630 -> 14400 tok) |
| floor deadline used by the client (s) | 30.0 | 30.0 | 30.0 | 30.0 | 30.0 | 30.0 | 30.0 | 30.0 | 30.0 | 30.0 |
| interactive TTFT p50 (s) | 3.104 | 3.523 | 4.694 | 4.404 | 3.764 | 2.575 | 2.214 | 3.053 | 1.013 | 3.425 |
| interactive TTFT p95 (s) | 4.322 | 4.576 | 4.914 | 4.938 | 3.790 | 2.616 | 3.530 | 3.662 | 1.570 | 4.259 |
| interactive TTFT warm p50 (s) | 3.104 | 3.523 | 4.694 | 4.404 | 3.764 | 2.575 | 2.214 | 3.053 | 1.013 | 3.425 |
| interactive TTFT warm p95 (s) | 4.322 | 4.576 | 4.914 | 4.938 | 3.790 | 2.616 | 3.530 | 3.662 | 1.570 | 4.259 |
| interactive decode p50 (tok/s) | 13.57 | 15.15 | 12.22 | 17.83 | 10.81 | 9.15 | 12.26 | 13.59 | 9.24 | 14.88 |
| interactive total p50 (s) | 5.965 | 6.213 | 7.850 | 6.583 | 7.212 | 5.888 | 5.041 | 5.401 | 4.891 | 5.750 |
| ambient TTFT p50 (s) [target] | 1.694 [tier-a] | 1.700 [tier-a] | 0.672 [tier-b] | 0.346 [tier-b] | 0.347 [tier-b] | 0.344 [tier-b] | 1.702 [tier-a] | 1.853 [tier-a] | 1.346 [tier-a] | 2.107 [tier-a] |
| scene TTFT p50 (s) [target] | 1.917 [tier-a] | 1.919 [tier-a] | 0.718 [tier-b] | 0.353 [tier-b] | 0.351 [tier-b] | 0.357 [tier-b] | 1.922 [tier-a] | 2.097 [tier-a] | 1.396 [tier-a] | 2.240 [tier-a] |
| floor TTFT p50 (s) [target] | 2.220 [tier-a] | 0.234 [tier-b] | 0.357 [tier-b] | 0.432 [tier-b] | 0.430 [tier-b] | 0.415 [tier-b] | 0.234 [tier-b] | 0.228 [tier-b] | 0.221 [tier-b] | 0.188 [tier-b] |
| floor TTFT p95 (s) | 2.480 | 0.377 | 0.437 | 0.576 | 0.572 | 0.548 | 0.377 | 0.241 | 0.229 | 0.230 |
| floor timeouts at the run's own deadline (count / of / rate) | 0 / 58 / 0.0 % | 0 / 58 / 0.0 % | 0 / 58 / 0.0 % | 0 / 58 / 0.0 % | 0 / 18 / 0.0 % | 0 / 18 / 0.0 % | 0 / 58 / 0.0 % | 0 / 58 / 0.0 % | 0 / 18 / 0.0 % | 0 / 18 / 0.0 % |
| floor misses at 1.0 s (recomputed from requests.jsonl) | 58 / 58 / 100.0 % | 0 / 58 / 0.0 % | 0 / 58 / 0.0 % | 0 / 58 / 0.0 % | 0 / 18 / 0.0 % | 0 / 18 / 0.0 % | 0 / 58 / 0.0 % | 0 / 58 / 0.0 % | 0 / 18 / 0.0 % | 0 / 18 / 0.0 % |
| requests (total / scored) | 390 / 377 | 390 / 377 | 210 / 203 | 390 / 377 | 130 / 117 | 130 / 117 | 390 / 377 | 390 / 377 | 130 / 117 | 130 / 117 |
| errors (non-timeout) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| timeouts | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| interactive prompt_tokens p50 | 15325 | 15325 | 15325 | 15324 | 16088 | 15010 | 15014 | 15014 | 15010 | 15010 |
| interactive cached_tokens p50 | 11200 | 11200 | 11200 | 11200 | 12800 | 12800 | 12800 | 12800 | 14112 | 11536 |
| interactive uncached_tokens p50 | 4125 | 4125 | 4125 | 4124 | 3288 | 2210 | 2214 | 2214 | 898 | 3474 |
| Tier B in-flight fraction of the run window (%) | n/a | 2.0 | 23.1 | 25.6 | 43.5 | 41.3 | 2.0 | 1.8 | 1.6 | 1.4 |
| prefix cache hit rate, Tier A (hits / queries) | 0.5039 (958400 / 1901853) | 0.5133 (960000 / 1870324) | 0.7310 (672000 / 919335) | 0.7310 (672000 / 919279) | 0.7906 (254400 / 321798) | 0.8528 (256000 / 300200) | 0.5694 (1054400 / 1851819) | 0.5668 (1049600 / 1851819) | 0.7545 (465696 / 617248) | 0.5313 (327952 / 617248) |
| prefix cache hit rate, Tier B (hits / queries) | n/a | 0.0000 (0 / 31529) | 0.6316 (220176 / 348577) | 0.6368 (625680 / 982518) | 0.6286 (205920 / 327561) | 0.6980 (228624 / 327561) | 0.1507 (4752 / 31529) | 0.4354 (13728 / 31529) | 0.4520 (4752 / 10513) | 0.4520 (4752 / 10513) |
| MTP acceptance rate on Tier A | 0.7470 | 0.7431 | 0.4831 | 0.4717 | 0.5267 | 0.5055 | 0.7586 | 0.7488 | n/a | 0.5033 |
| MTP accepted / drafted on Tier A | 11852 / 15867 | 11737 / 15795 | 1390 / 2877 | 1435 / 3042 | 493 / 936 | 417 / 825 | 11618 / 15315 | 11600 / 15492 | n/a | 4305 / 8554 |
| preemptions (Tier A / Tier B) | 0 / n/a | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| GPU power mean / p50 / p90 / max (W), 1 Hz | 30.1 / 17.4 / 67.9 / 72.8 | 30.0 / 17.8 / 66.8 / 72.6 | 18.6 / 11.2 / 45.7 / 54.5 | 20.7 / 11.6 / 46.1 / 62.0 | 21.6 / 11.8 / 46.0 / 51.6 | 20.1 / 11.6 / 36.8 / 54.1 | 27.4 / 14.6 / 59.0 / 71.3 | 27.2 / 17.9 / 55.4 / 66.8 | 25.2 / 26.2 / 51.4 / 69.8 | 26.3 / 11.9 / 60.9 / 69.7 |
| GPU util mean / p90 (%) | 44.9 / 96 | 45.3 / 96 | 25.2 / 96 | 29.9 / 96 | 42.0 / 96 | 38.1 / 96 | 42.4 / 96 | 45.7 / 96 | 62.0 / 96 | 40.6 / 96 |
| GPU temp max (C) | 65 | 65 | 55 | 58 | 58 | 57 | 62 | 61 | 61 | 61 |
| SM clock min / mean (MHz) | 2372 / 2403 | 2366 / 2403 | 2385 / 2409 | 2385 / 2396 | 2385 / 2408 | 2392 / 2409 | 2379 / 2395 | 2385 / 2406 | 2379 / 2407 | 2379 / 2405 |
| throttle reasons seen | 0x0000000000000000 | 0x0000000000000000 | 0x0000000000000000 | 0x0000000000000000 | 0x0000000000000000 | 0x0000000000000000 | 0x0000000000000000 | 0x0000000000000000 | 0x0000000000000000 | 0x0000000000000000 |
| MemAvailable min (GiB) | 27.2 | 27.6 | 27.5 | 27.7 | 27.8 | 27.9 | 27.8 | 26.8 | 28.8 | 26.6 |
| gpu.csv rows / median sample interval (s) | 1860 / 1.00 | 1860 / 1.00 | 1860 / 1.00 | 1860 / 1.00 | 660 / 1.00 | 660 / 1.00 | 1860 / 1.00 | 1860 / 1.00 | 660 / 1.00 | 660 / 1.00 |

### Floor distribution — `r0-control`

Floor stream, post-warm-up records from `bench/03/runs/r0-control/requests.jsonl` (58 fires, 58 with a first content token, client deadline 30 s).

| statistic | floor TTFT (s) | floor total (s) |
|---|---|---|
| p50 | 2.220 | 2.358 |
| p90 | 2.468 | 2.610 |
| p95 | 2.480 | 2.621 |
| p99 | 2.483 | 2.625 |
| max | 2.484 | 2.626 |
| min | 1.911 | 2.043 |
| mean | 2.214 | 2.354 |

| deadline (s) | misses | of | miss rate | passes at 95 % |
|---|---|---|---|---|
| 1.0 | 58 | 58 | 100.0 % | no |
| 1.5 | 58 | 58 | 100.0 % | no |
| 2.0 | 40 | 58 | 69.0 % | no |
| 2.5 | 0 | 58 | 0.0 % | yes |
| 3.0 | 0 | 58 | 0.0 % | yes |

Smallest deadline this run would have passed at 95 %: **2.480 s** (the p95 of floor TTFT; at that deadline 5 % of fires miss by definition).
