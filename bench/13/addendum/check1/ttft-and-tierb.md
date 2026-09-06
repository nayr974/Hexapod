# check 1 (as it will run, rerun)
# arm window from the runs rows: 2026-09-06T20:49:12.406Z .. 2026-09-06T20:55:32.578Z

## runs.ttft_ms (engine-side: from _start_run, i.e. AFTER the gates) per turn

| # | run | gate | runs.ttft_ms | runs.total_ms | prompt | cached | uncached |
|---|---|---|---|---|---|---|---|
| 1 | `r108bd114471a` | `presence:daemon-stale rest:awake floor:solo` | 662 | 5452 | 29130 | 28224 | 906 |
| 2 | `r084744e4b4b8` | `presence:daemon-stale rest:awake floor:solo admission:queued` | 1470 | 16107 | 29190 | 28224 | 966 |
| 3 | `r60be8bfbceeb` | `presence:daemon-stale rest:awake floor:solo` | 727 | 10304 | 29185 | 28224 | 961 |
| 4 | `r7ef5f2881a7b` | `presence:daemon-stale rest:awake floor:solo` | 723 | 5661 | 29151 | 28224 | 927 |
| 5 | `rafad60aaf752` | `presence:daemon-stale rest:awake floor:solo` | 740 | 31707 | 29384 | 28224 | 1160 |
| 6 | `r4b72bf738bf0` | `presence:daemon-stale rest:awake floor:solo` | 770 | 16396 | 29270 | 28224 | 1046 |
| 7 | `rf106ac6cbee5` | `presence:daemon-stale rest:awake floor:solo` | 1412 | 14683 | 28680 | 28224 | 456 |
| 8 | `rc113b1ef79a1` | `presence:daemon-stale rest:awake floor:solo admission:queued` | 2983 | 10041 | 28698 | 28224 | 474 |
| 9 | `rc6a98e924895` | `presence:daemon-stale rest:awake floor:solo` | 1500 | 12718 | 28766 | 28224 | 542 |
| 10 | `r2e076d487720` | `presence:daemon-stale rest:awake floor:solo` | 1915 | 46774 | 28786 | 28224 | 562 |

- runs.ttft_ms n=10 p50=770 p90=1915 min=662 max=2983

## Tier B `model_gateway` rows in the arm window, by tags.kind
  tier='a'      kind='turn'               n=25
  tier='a'      kind='warm'               n=2
  tier='embed'  kind='recall'             n=12
  tier='embed'  kind='recall.write'       n=23
  -- floor-classify calls in the window: **0** over 10 turns

## Every `runs` row in the arm window, including turns this arm did not feed
  [FED  ] r108bd114471a sess=reachy 2026-09-06T20:49:12.406Z..2026-09-06T20:49:17.859Z ttft=662 gate='presence:daemon-stale rest:awake floor:solo'
  [other] rb532629a1d8e sess=reachy 2026-09-06T20:49:31.139Z..2026-09-06T20:49:43.539Z ttft=704 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] r084744e4b4b8 sess=reachy 2026-09-06T20:49:43.541Z..2026-09-06T20:49:59.649Z ttft=1470 gate='presence:daemon-stale rest:awake floor:solo admission:queued'
  [FED  ] r60be8bfbceeb sess=reachy 2026-09-06T20:50:20.784Z..2026-09-06T20:50:31.089Z ttft=727 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] r7ef5f2881a7b sess=reachy 2026-09-06T20:50:53.430Z..2026-09-06T20:50:59.092Z ttft=723 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] rafad60aaf752 sess=reachy 2026-09-06T20:51:15.831Z..2026-09-06T20:51:47.539Z ttft=740 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] r4b72bf738bf0 sess=reachy 2026-09-06T20:52:12.668Z..2026-09-06T20:52:29.066Z ttft=770 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] rf106ac6cbee5 sess=reachy 2026-09-06T20:52:47.225Z..2026-09-06T20:53:01.910Z ttft=1412 gate='presence:daemon-stale rest:awake floor:solo'
  [other] rc0026a82cc01 sess=reachy 2026-09-06T20:53:26.789Z..2026-09-06T20:53:37.595Z ttft=1440 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] rc113b1ef79a1 sess=reachy 2026-09-06T20:53:37.598Z..2026-09-06T20:53:47.639Z ttft=2983 gate='presence:daemon-stale rest:awake floor:solo admission:queued'
  [FED  ] rc6a98e924895 sess=reachy 2026-09-06T20:54:06.583Z..2026-09-06T20:54:19.302Z ttft=1500 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] r2e076d487720 sess=reachy 2026-09-06T20:54:45.804Z..2026-09-06T20:55:32.578Z ttft=1915 gate='presence:daemon-stale rest:awake floor:solo'
