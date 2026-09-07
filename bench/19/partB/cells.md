# Task 19 Part B: the four cells

Source: `/home/ryan/Repos/Hexapod/bench/19/partB/runs` (one directory per cell, one per run).
`RTF` is audio seconds produced per wall second: **above 1.0 is faster
than real time**. The next column is the reciprocal, the sense task 05,
06 and 17 report (`gx10-2` standalone: 0.734).

| cell | runs | **first chunk** ms (engine→brain), p50 (min–max) | **RTF** audio s / wall s | wall s / audio s | **Pi behind** % of reply wall | Pi slow % of chunks | Pi max_gap ms | **brain − Pi** s |
|---|---|---|---|---|---|---|---|---|
| `local-idle` | 6 | 721 (560–872) | 1.098 | 0.936 | 74.6 | 18.1 | 3554 | -9.951 |
| `local-busy` | 6 | 3602 (3559–4612) | 0.601 | 1.78 | 75.5 | 14.9 | 3578 | -8.565 |

## The LAN hop's share (Part B.3)

No run on the remote arm yet, so the hop's share has nothing to subtract.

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

## What is missing

- cells with no run at all: `remote-idle`, `remote-busy`
- `local-busy`: runs [1, 2, 3] have no Pi `ws-speak summary` row, so their arrival deficit and the head link's share are empty. A `--via tts` run is spoken to the driver's socket on this box and never reaches the Pi; only `--via run` puts the Pi on the far end.
- `local-idle`: runs [1, 2, 3] have no Pi `ws-speak summary` row, so their arrival deficit and the head link's share are empty. A `--via tts` run is spoken to the driver's socket on this box and never reaches the Pi; only `--via run` puts the Pi on the far end.

