# gx10-2 clip spend, task 53 — rows for `bench/53/clip-ledger.md`

Written **as the requests were sent**, not reconstructed afterwards, which is the
ledger's own maintenance rule. `bench/53/clip-ledger.md` was not yet on origin
when this ran; these rows are for it to absorb.

## Spent on Tier B (gx10-2, `tier-b`, Qwen3.5-4B) 2026-09-20 ~11:30Z, C.5 re-run

| clip | offset | arm | engine | state |
|---|---|---|---|---|
| `off004-f8.mp4` | 4 s | pixels-distinct + embeds-distinct | Tier B | **SPENT** |
| `off012-f8.mp4` | 12 s | pixels-distinct + embeds-distinct | Tier B | **SPENT** |
| `off020-f8.mp4` | 20 s | pixels-distinct + embeds-distinct | Tier B | **SPENT** |
| `off028-f8.mp4` | 28 s | pixels-distinct + embeds-distinct | Tier B | **SPENT** |
| `off036-f8.mp4` | 36 s | pixels-distinct + embeds-distinct | Tier B | **SPENT** |
| `off044-f8.mp4` | 44 s | pixels-distinct + embeds-distinct | Tier B | **SPENT** |

`off052` … `off092` (52, 60, 68, 76, 84, 92 s) are **UNSPENT on Tier B** and are
this box's reserve-behind-the-reserve. They are the last cheap cold set here; the
next one costs gx10-1 a build and this box a transfer.

## Previously spent on Tier B, from this box's record

`scene-1-f8` … `scene-6-f8` (offsets 2, 10, 18, 26, 34, 42): **SPENT**, C.3, C.4,
C.5's first run and the arms.

`scene-1-f5` … `scene-6-f5`: **no request in this box's record carried them to
Tier B.** That is a record, not a measurement — coldness cannot be checked
without spending it. gx10-1's ledger work found `scene-2-f5` and `scene-3-f5`
spent on **Tier A**, which does not bear on Tier B but does narrow what "unspent"
was ever worth as a claim.
