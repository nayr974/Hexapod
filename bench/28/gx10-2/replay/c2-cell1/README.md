# C.2 cell 1 — perception OFF

Armed `2026-09-12T04:21:27.972Z`, **+183.070 s** before gx10-1's actual start
`04:24:31.041695Z`; gap 0.000 s. Stopped 04:43:28.822Z.
`tts_posts_live=78 tts_posts_merged=78 backfilled_extra=0`.

This is the **re-run**; the first attempt is void — see `c2-perception/README.md`
for the nine-hour ghost speaker that voided it and the before/after that proved
the kill.

**Speak arm** `04:24:31.045Z .. 04:25:33.876Z`, 62.831 s, 3 clean runs. That is
the comparison window; see `c2-cell2/README.md` for the paired slice.

**Whole cell**, for reference and not for comparison: 78 completions
04:24:31.283Z .. 04:32:15.387Z, **22 sockets, ZERO overlaps**, median interval
4.756 s. 81 Tier B transactions inside the cell, 3 in the lead.

**Lead (183 s):** GPU median 4 %, >50 % in 3.3 % of samples, power median 12.1 W,
and one **reflective pass** at 04:23:34–44Z — Tier B `rx +1954` then `tx +1177`,
GPU 96 %, no synthesis. The pass is in the lead, not the cell.

## A correction made in this cell's reporting

This box told gx10-1 twice that "Tier B is flat" in cell 1, from
`tierb_tx 0 -> 0`, `rx 0 -> 0`, `socks 0 -> 0` at the capture's endpoints. **The
counters are per-socket and reset when the socket closes**, so a completed round
trip leaves no trace in the endpoints: every transaction is `rx +N`, then `tx +M`
with `socks` 1, then both back to 0. Counting transitions instead of comparing
endpoints gives **84**, of which **81 are inside the cell**.

**A gauge that returns to zero is not a gauge that never moved.** Same shape as
reading `ip route get` as proof a route was absent — a true single reading, a
wrong inference from it.
