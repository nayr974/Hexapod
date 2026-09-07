# Task 19 Part B: the four cells

Source: `bench/19/partB` (one directory per cell, one per run).
`RTF` is audio seconds produced per wall second: **above 1.0 is faster
than real time**. The next column is the reciprocal, the sense task 05,
06 and 17 report (`gx10-2` standalone: 0.734).

| cell | runs | **first chunk** ms (engine→brain), p50 (min–max) | **RTF** audio s / wall s | wall s / audio s | **Pi behind** % of reply wall | Pi slow % of chunks | Pi max_gap ms | **brain − Pi** s |
|---|---|---|---|---|---|---|---|---|
| `self-check` | 1 | 500 (500) | 0.874 | 1.144 | 13.9 | 3 | 1097 | -3.7 |

## The LAN hop's share (Part B.3)

| cell | runs | brain-seen first chunk ms | `gx10-2` standalone ms (task 17 C.2) | **hop's share** ms |
|---|---|---|---|---|
| `self-check` | 1 | 500 (500) | 556.2 | -56 (-56) |

## Every run behind those medians

| cell | run | started | first chunk ms | audio s | produce s | RTF | chunks | send lag p50 ms | send lag max ms | Pi behind % | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `self-check` | 1 | 2025-09-04T15:33:20.000Z | 500 | 9 | 10.3 | 0.874 | 90 | 2 | 2 | 13.9 | run-borne, text not fixed |

## What is missing

- cells with no run at all: `local-idle`, `local-busy`, `remote-idle`, `remote-busy`

