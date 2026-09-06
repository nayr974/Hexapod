# check 2 (like-for-like)
# arm window from the runs rows: 2026-09-06T20:38:18.305Z .. 2026-09-06T20:44:32.443Z

## runs.ttft_ms (engine-side: from _start_run, i.e. AFTER the gates) per turn

| # | run | gate | runs.ttft_ms | runs.total_ms | prompt | cached | uncached |
|---|---|---|---|---|---|---|---|
| 1 | `re0a92c9e0e92` | `presence:present rest:awake floor:shadow:classifier:ambient` | 1487 | 3008 | 28761 | 26656 | 2105 |
| 2 | `r5584bb1f8a8b` | `presence:present rest:awake floor:shadow:classifier:ambient` | 1496 | 18515 | 28854 | 28224 | 630 |
| 3 | `rbaf17a6bfd80` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | 1502 | 11192 | 28859 | 28224 | 635 |
| 4 | `rab401df8fd61` | `presence:daemon-stale rest:awake floor:solo admission:queued` | 2602 | 13747 | 28718 | 28224 | 494 |
| 5 | `rc5a9b3481b19` | `presence:present rest:awake floor:shadow:classifier:ambient` | 1555 | 15932 | 28943 | 28224 | 719 |
| 6 | `rffd9db9bcf55` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | 1572 | 11307 | 28963 | 28224 | 739 |
| 7 | `r5c46def6d1d0` | `presence:daemon-stale rest:awake floor:solo` | 1584 | 24470 | 28989 | 28224 | 765 |
| 8 | `r91c518e893b9` | `presence:present rest:awake floor:shadow:classifier:ambient` | 1631 | 7078 | 29010 | 28224 | 786 |
| 9 | `rd3de965e1a8a` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | 1669 | 28413 | 29123 | 28224 | 899 |
| 10 | `r98152385ac44` | `presence:present rest:awake floor:shadow:classifier:ambient` | 1728 | 12151 | 29167 | 28224 | 943 |

- runs.ttft_ms n=10 p50=1572 p90=1728 min=1487 max=2602

## Tier B `model_gateway` rows in the arm window, by tags.kind
  tier='a'      kind='turn'               n=23
  tier='b'      kind='floor-classify'     n=7
  tier='embed'  kind='recall'             n=10
  tier='embed'  kind='recall.write'       n=23
  -- floor-classify calls in the window: **7** over 10 turns
     id=2737 2026-09-06T20:38:37.305Z total_ms=830.191 prompt=283 cached=0
     id=2749 2026-09-06T20:39:23.966Z total_ms=831.548 prompt=287 cached=0
     id=2781 2026-09-06T20:40:35.193Z total_ms=827.631 prompt=281 cached=0
     id=2793 2026-09-06T20:41:19.655Z total_ms=826.902 prompt=287 cached=0
     id=2816 2026-09-06T20:42:44.126Z total_ms=831.064 prompt=279 cached=0
     id=2839 2026-09-06T20:43:12.519Z total_ms=836.324 prompt=297 cached=0
     id=2851 2026-09-06T20:44:20.289Z total_ms=828.649 prompt=301 cached=0

## Every `runs` row in the arm window, including turns this arm did not feed
  [FED  ] re0a92c9e0e92 sess=reachy 2026-09-06T20:38:18.305Z..2026-09-06T20:38:21.318Z ttft=1487 gate='presence:present rest:awake floor:shadow:classifier:ambient'
  [FED  ] r5584bb1f8a8b sess=reachy 2026-09-06T20:38:37.307Z..2026-09-06T20:38:55.823Z ttft=1496 gate='presence:present rest:awake floor:shadow:classifier:ambient'
  [FED  ] rbaf17a6bfd80 sess=reachy 2026-09-06T20:39:23.969Z..2026-09-06T20:39:35.163Z ttft=1502 gate='presence:daemon-stale rest:awake floor:shadow:classifier:ambient'
  [other] r6cebbe642bdf sess=reachy 2026-09-06T20:39:55.734Z..2026-09-06T20:40:04.320Z ttft=1409 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] rab401df8fd61 sess=reachy 2026-09-06T20:40:04.323Z..2026-09-06T20:40:18.072Z ttft=2602 gate='presence:daemon-stale rest:awake floor:solo admission:queued'
  [FED  ] rc5a9b3481b19 sess=reachy 2026-09-06T20:40:35.201Z..2026-09-06T20:40:51.135Z ttft=1555 gate='presence:present rest:awake floor:shadow:classifier:ambient'
  [FED  ] rffd9db9bcf55 sess=reachy 2026-09-06T20:41:19.662Z..2026-09-06T20:41:30.997Z ttft=1572 gate='presence:daemon-stale rest:awake floor:shadow:classifier:ambient'
  [FED  ] r5c46def6d1d0 sess=reachy 2026-09-06T20:41:50.377Z..2026-09-06T20:42:14.849Z ttft=1584 gate='presence:daemon-stale rest:awake floor:solo'
  [FED  ] r91c518e893b9 sess=reachy 2026-09-06T20:42:44.133Z..2026-09-06T20:42:51.212Z ttft=1631 gate='presence:present rest:awake floor:shadow:classifier:ambient'
  [other] rf13161b4e4e3 sess=reachy 2026-09-06T20:42:51.215Z..2026-09-06T20:43:04.604Z ttft=2662 gate='presence:present rest:awake floor:shadow:margin:ambient admission:queued'
  [FED  ] rd3de965e1a8a sess=reachy 2026-09-06T20:43:12.522Z..2026-09-06T20:43:40.936Z ttft=1669 gate='presence:daemon-stale rest:awake floor:shadow:classifier:ambient'
  [FED  ] r98152385ac44 sess=reachy 2026-09-06T20:44:20.291Z..2026-09-06T20:44:32.443Z ttft=1728 gate='presence:present rest:awake floor:shadow:classifier:ambient'
