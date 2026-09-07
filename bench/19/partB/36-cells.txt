# Task 19 Part B: the four cells

Source: `/home/ryan/Repos/Hexapod/bench/19/partB/runs` (one directory per cell, one per run).
`RTF` is audio seconds produced per wall second: **above 1.0 is faster
than real time**. The next column is the reciprocal, the sense task 05,
06 and 17 report (`gx10-2` standalone: 0.734).

| cell | runs | **first chunk** ms (engine→brain), p50 (min–max) | **RTF** audio s / wall s | wall s / audio s | **Pi behind** % of reply wall | Pi slow % of chunks | Pi max_gap ms | **brain − Pi** s |
|---|---|---|---|---|---|---|---|---|
| `local-idle` | 6 | 721 (560–872) | 1.098 | 0.936 | 74.6 | 18.1 | 3554 | -9.951 |
| `local-busy` | 6 | 3602 (3559–4612) | 0.601 | 1.78 | 75.5 | 14.9 | 3578 | -8.565 |
| `remote-idle` | 6 | 579 (567–654) | 1.268 | 0.788 | 66.5 | 21.6 | 571 | -10.715 |
| `remote-busy` | 6 | 576 (565–591) | 1.254 | 0.797 | 66.5 | 20.9 | 566 | -10.306 |

## The LAN hop's share (Part B.3)

| cell | runs | brain-seen first chunk ms | `gx10-2` standalone ms (task 17 C.2) | **hop's share** ms |
|---|---|---|---|---|
| `remote-busy` | 6 | 576 (565–591) | 556.2 | 20 (8–35) |
| `remote-idle` | 6 | 579 (567–654) | 556.2 | 23 (11–98) |

## Every run behind those medians

| cell | run | started | first chunk ms | audio s | produce s | RTF | chunks | send lag p50 ms | send lag max ms | Pi behind % | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `local-busy` | 1 | 2026-09-07T10:21:59.369Z | 3953 | 18.72 | 41.86 | 0.447 | 31 | 1.609 | 2.588 | — |  |
| `local-busy` | 2 | 2026-09-07T10:22:56.663Z | 4612 | 18.72 | 42.46 | 0.441 | 31 | 1.589 | 2.576 | — |  |
| `local-busy` | 3 | 2026-09-07T10:23:54.511Z | 3630 | 18.72 | 42.46 | 0.441 | 31 | 2.107 | 2.52 | — |  |
| `local-busy` | 4 | 2026-09-07T10:24:50.452Z | 3559 | 35.84 | 47.45 | 0.755 | 60 | 1.471 | 2.367 | 75.5 | run-borne, text not fixed |
| `local-busy` | 5 | 2026-09-07T10:25:54.679Z | 3571 | 35.84 | 47.48 | 0.755 | 60 | 2.091 | 2.417 | 75.6 | run-borne, text not fixed |
| `local-busy` | 6 | 2026-09-07T10:26:59.134Z | 3574 | 31.36 | 39.67 | 0.79 | 52 | 1.378 | 2.333 | 72.3 | run-borne, text not fixed |
| `local-idle` | 1 | 2026-09-07T10:18:12.889Z | 572 | 18.72 | 14.64 | 1.279 | 31 | 2.199 | 2.527 | — |  |
| `local-idle` | 2 | 2026-09-07T10:18:38.883Z | 570 | 18.72 | 14.56 | 1.286 | 31 | 2.086 | 2.393 | — |  |
| `local-idle` | 3 | 2026-09-07T10:19:04.722Z | 560 | 18.72 | 14.57 | 1.285 | 31 | 2.169 | 2.494 | — |  |
| `local-idle` | 4 | 2026-09-07T10:19:26.177Z | 871 | 37.6 | 41.01 | 0.917 | 62 | 1.476 | 2.421 | 74.4 | run-borne, text not fixed |
| `local-idle` | 5 | 2026-09-07T10:20:19.735Z | 872 | 35.52 | 38.99 | 0.911 | 59 | 1.837 | 2.465 | 75.2 | run-borne, text not fixed |
| `local-idle` | 6 | 2026-09-07T10:21:11.518Z | 871 | 35.52 | 39.11 | 0.908 | 59 | 1.371 | 2.39 | 74.6 | run-borne, text not fixed |
| `remote-busy` | 1 | 2026-09-07T10:39:31.540Z | 591 | 18.72 | 14.8 | 1.265 | 71 | 1.053 | 1.547 | — |  |
| `remote-busy` | 2 | 2026-09-07T10:40:03.377Z | 565 | 18.72 | 15.87 | 1.18 | 75 | 1.017 | 1.536 | — |  |
| `remote-busy` | 3 | 2026-09-07T10:40:33.869Z | 576 | 18.72 | 15.9 | 1.177 | 70 | 1.155 | 1.521 | — |  |
| `remote-busy` | 4 | 2026-09-07T10:40:59.974Z | 575 | 33.84 | 26.47 | 1.278 | 122 | 1.008 | 1.644 | 66.5 | run-borne, text not fixed |
| `remote-busy` | 5 | 2026-09-07T10:41:43.361Z | 579 | 30.16 | 24.25 | 1.244 | 114 | 0.966 | 1.561 | 66.5 | run-borne, text not fixed |
| `remote-busy` | 6 | 2026-09-07T10:42:24.477Z | 565 | 43.76 | 34.36 | 1.274 | 170 | 0.988 | 6.496 | 66.9 | run-borne, text not fixed |
| `remote-idle` | 1 | 2026-09-07T10:35:54.084Z | 654 | 18.72 | 14.9 | 1.257 | 66 | 1.14 | 1.438 | — |  |
| `remote-idle` | 2 | 2026-09-07T10:36:20.269Z | 576 | 18.72 | 14.75 | 1.269 | 70 | 1.092 | 1.316 | — |  |
| `remote-idle` | 3 | 2026-09-07T10:36:46.290Z | 567 | 18.72 | 14.76 | 1.268 | 65 | 1.117 | 1.322 | — |  |
| `remote-idle` | 4 | 2026-09-07T10:37:14.285Z | 583 | 35.6 | 28.11 | 1.267 | 139 | 0.99 | 1.594 | 66.9 | run-borne, text not fixed |
| `remote-idle` | 5 | 2026-09-07T10:37:55.039Z | 576 | 36.08 | 28.45 | 1.268 | 128 | 0.843 | 1.558 | 66.5 | run-borne, text not fixed |
| `remote-idle` | 6 | 2026-09-07T10:38:36.140Z | 594 | 36.08 | 28.41 | 1.27 | 138 | 0.886 | 3.186 | 65.3 | run-borne, text not fixed |

## What is missing

- `local-busy`: runs [1, 2, 3] have no Pi `ws-speak summary` row, so their arrival deficit and the head link's share are empty. A `--via tts` run is spoken to the driver's socket on this box and never reaches the Pi; only `--via run` puts the Pi on the far end.
- `local-idle`: runs [1, 2, 3] have no Pi `ws-speak summary` row, so their arrival deficit and the head link's share are empty. A `--via tts` run is spoken to the driver's socket on this box and never reaches the Pi; only `--via run` puts the Pi on the far end.
- `remote-busy`: runs [1, 2, 3] have no Pi `ws-speak summary` row, so their arrival deficit and the head link's share are empty. A `--via tts` run is spoken to the driver's socket on this box and never reaches the Pi; only `--via run` puts the Pi on the far end.
- `remote-idle`: runs [1, 2, 3] have no Pi `ws-speak summary` row, so their arrival deficit and the head link's share are empty. A `--via tts` run is spoken to the driver's socket on this box and never reaches the Pi; only `--via run` puts the Pi on the far end.

