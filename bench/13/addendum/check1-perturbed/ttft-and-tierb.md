# check 1 (as it will run)
# arm window from the runs rows: 2026-09-06T20:29:26.007Z .. 2026-09-06T20:35:39.106Z

## runs.ttft_ms (engine-side: from _start_run, i.e. AFTER the gates) per turn

| # | run | gate | runs.ttft_ms | runs.total_ms | prompt | cached | uncached |
|---|---|---|---|---|---|---|---|
| 1 | `r919ea56f657b` | `presence:daemon-stale rest:awake floor:solo` | 1455 | 5869 | 27247 | 26656 | 591 |
| 2 | `r06c6009e8b65` | `presence:daemon-stale rest:awake floor:solo admission:queued` | 1778 | 19106 | 27295 | 26656 | 639 |
| 3 | `rcda049a3e1b3` | `presence:daemon-stale rest:awake floor:solo` | 3203 | 13031 | 27394 | 26656 | 738 |
| 4 | `rc2a2cc742431` | `presence:daemon-stale rest:awake floor:solo admission:queued` | 1968 | 2761 | 27200 | 25088 | 2112 |
| 5 | `rb1f6d925eaaf` | `presence:daemon-stale rest:awake floor:solo` | 1118 | 37545 | 27421 | 26656 | 765 |
| 6 | `r22c6633d75bf` | `presence:daemon-stale rest:awake floor:solo` | 1214 | 13985 | 27462 | 26656 | 806 |
| 7 | `re7838b8c2719` | `presence:daemon-stale rest:awake floor:solo` | 1243 | 19476 | 27482 | 26656 | 826 |
| 8 | `r1fa16e4cf27d` | `presence:daemon-stale rest:awake floor:solo admission:queued` | 2943 | 16293 | 28679 | 28224 | 455 |
| 9 | `r029f7513c49f` | `presence:daemon-stale rest:awake floor:solo` | 1444 | 11863 | 28710 | 28224 | 486 |
| 10 | `re304606f5a53` | `presence:daemon-stale rest:awake floor:solo` | 1463 | 14226 | 28737 | 28224 | 513 |

- runs.ttft_ms n=10 p50=1455 p90=2943 min=1118 max=3203

## Tier B `model_gateway` rows in the arm window, by tags.kind
  tier='a'      kind='turn'               n=25
  tier='a'      kind='warm'               n=1
  tier='embed'  kind='recall'             n=11
  tier='embed'  kind='recall.write'       n=25
  -- floor-classify calls in the window: **0** over 10 turns

## Every `runs` row in the arm window, including turns this arm did not feed
  [FED  ] r919ea56f657b sess=reachy 2026-09-06T20:29:26.007Z..2026-09-06T20:29:31.877Z ttft=1455 gate='presence:daemon-stale rest:awake floor:solo'
  [other] r998a25248f78 sess=reachy 2026-09-06T20:29:46.500Z..2026-09-06T20:30:00.796Z ttft=1471 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] r06c6009e8b65 sess=reachy 2026-09-06T20:30:00.798Z..2026-09-06T20:30:19.904Z ttft=1778 gate='presence:daemon-stale rest:awake floor:solo admission:queued'
  [FED  ] rcda049a3e1b3 sess=reachy 2026-09-06T20:30:39.670Z..2026-09-06T20:30:52.702Z ttft=3203 gate='presence:daemon-stale rest:awake floor:solo'
  [other] r28b89083085c sess=reachy 2026-09-06T20:31:12.748Z..2026-09-06T20:31:20.100Z ttft=1467 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] rc2a2cc742431 sess=reachy 2026-09-06T20:31:20.102Z..2026-09-06T20:31:22.864Z ttft=1968 gate='presence:daemon-stale rest:awake floor:solo admission:queued'
  [FED  ] rb1f6d925eaaf sess=reachy 2026-09-06T20:31:35.533Z..2026-09-06T20:32:13.080Z ttft=1118 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] r22c6633d75bf sess=reachy 2026-09-06T20:32:39.402Z..2026-09-06T20:32:53.388Z ttft=1214 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] re7838b8c2719 sess=reachy 2026-09-06T20:33:14.270Z..2026-09-06T20:33:33.748Z ttft=1243 gate='presence:daemon-stale rest:awake floor:solo'
  [other] r448f320a060d sess=reachy 2026-09-06T20:33:54.482Z..2026-09-06T20:34:07.553Z ttft=2285 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] r1fa16e4cf27d sess=reachy 2026-09-06T20:34:07.556Z..2026-09-06T20:34:23.850Z ttft=2943 gate='presence:daemon-stale rest:awake floor:solo admission:queued'
  [FED  ] r029f7513c49f sess=reachy 2026-09-06T20:34:48.862Z..2026-09-06T20:35:00.726Z ttft=1444 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] re304606f5a53 sess=reachy 2026-09-06T20:35:24.878Z..2026-09-06T20:35:39.106Z ttft=1463 gate='presence:daemon-stale rest:awake floor:solo'
