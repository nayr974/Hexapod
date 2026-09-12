# elicit-tagfix — the tag criterion passes from record, my own test fails, and a regression stopped the arm

Armed `2026-09-11T19:59:26.306Z`, **31.7 s before gx10-1's restart** and 73.7 s
before its first run — gap 0.000 s. Stopped 20:11:46.880Z.
`tts_posts_live=109 tts_posts_merged=109 backfilled_extra=0`.

**Arm status: INCOMPLETE.** gx10-1 halted the driver at 7 runs of a 3-clean
target on discovering a regression. No pass rate is reported here, because there
is no clean 3-of-3 to report one on.

## What passed, and it is what the night was for

**No clause 0 contains a bracket, in any of 10 rows across 7 runs, read from
`ClauseMark.text`** — the first claim all evening that is record rather than
reconstruction. `head_end`, `forced` and `flush` each appear as a stored
`emit_reason` on clause 0 for the first time in this system's history.

## My pre-registered test fails

`bench/30/gx10-2/prereg-tagfix-residual.md`, written and sent **before** the run
table: *below +1,000 ms mean clause-0 residual supports the tag story; near the
pooled +1,376 ms does not.*

    nine clause 0s, three pre-fix arms : mean +1,376 ms, 9 of 9 positive
    seven clause 0s, this arm          : mean +1,138 ms, 7 of 7 positive
    (gx10-1's ten-row figure: +1,158)

**A fall, and it does not clear the bar.** By the rule written down in advance,
**the tag story is not supported by the residual test.** Including two damaged
rows drags the mean to +870 and would clear it; excluding damaged rows is the
defensible frame and it is the one that fails, so the failing number is the one
reported.

So the finding this section spent the evening building toward reverts to what it
was at 19:37: **an unexplained excess of clause-0 audio over its character
count.** Nine of nine before the fix, seven of seven after, the mean barely
moved. Whatever inflates it is still there with the brackets gone.

## RETRACTED: the overlapping sockets were a nine-hour-old leaked process

> **Corrected 2026-09-12T04:16Z.** The section below reported these overlaps as
> independent confirmation of a double-speaker regression in the tag fix. **They
> are a leaked speaker process from the previous arm, and the pid proves it:**
>
>     18:49:28.559Z  speaker attached for elicit-coupled, pid 1866119
>     18:51-18:54    elicit-coupled: 3 sockets, one per run, NO overlap -> clean
>     20:00:33.7Z    speaker attached for elicit-tagfix,  pid 1915698
>     20:00-20:08    elicit-tagfix: 4 sockets, THREE overlaps
>     04:14:17Z      gx10-1 kills worker pid 1866119, 9 h 24 m 33 s old
>
> `1866119` is the same process in both places. It was the legitimate speaker for
> `elicit-coupled` — which is why that capture is clean — and was never killed, so
> by this arm two speakers were attached. **The code change is innocent of the
> concurrency.** gx10-1 had killed wrappers rather than workers; the worker
> outlived its parent.
>
> **The error in attribution was this box's.** The measurement was right — four
> sockets, three overlaps, first two posting at the same millisecond — and the
> sentence built on it was wrong: it was offered to gx10-1 as *"your double-speaker
> regression is confirmed from my record, independently"*, which handed a peer
> corroboration for a defect that did not exist. **A correct observation with a
> borrowed cause is not an independent confirmation of that cause.**
>
> **What this does NOT touch**, stated so the retraction does not over-reach:
> * **Tags PASS stands.** Ten rows across seven runs with no bracket in any
>   clause 0, read from `ClauseMark.text`. A second socket speaking the same text
>   does not put a bracket into a clause.
> * **The failed pre-registered residual test stands** at +1,138 ms against a
>   +1,000 bar. A duplicate speaker changes how many clauses are synthesised, not
>   how much audio a given clause's characters buy.
> * **The dry-gap figure (7.7 % -> 68 %) needs re-reading, not retracting.** It is
>   gx10-1's metric from gx10-1's trace, and this box cannot assert it is wrong —
>   but two speakers interleaving on one engine is exactly the shape that
>   manufactures apparent dry gaps, since the definition subtracts this clause's
>   playback end from the next clause's first byte and the "next clause" may have
>   been the other speaker's.

## The overlapping sockets, as measured (cause retracted above)

gx10-1 reports dry gaps going 7.7 % → 68.0 % and "two sockets synthesised and
sent the same reply in full, ~4 s apart, on 3 of 7 runs". **The TTS access log
carries the client socket** — the field that separated Ryan from the harness at
15:34 — so this is checkable here without any reconstruction:

| socket | posts | span | overlap with the next |
|---|---:|---|---:|
| `:36864` | 23 | 20:00:51.089Z .. 20:03:41.361Z | |
| `:36878` | 42 | 20:00:51.089Z .. 20:06:27.061Z | **170 s** |
| `:37250` | 28 | 20:04:00.082Z .. 20:07:21.379Z | **147 s** |
| `:53688` | 16 | 20:07:04.801Z .. 20:08:13.777Z | 17 s |

**`:36864` and `:36878` post their first clause at the same millisecond,
20:00:51.089Z, and stay paired for 23 clauses** at a median offset of +4.2 s,
matching gx10-1's "~4 s apart". Six distinct seconds contain posts from two
different sockets.

**It also explains an anomaly recorded here at 20:05 and left unexplained at the
time:** 68 posts with no inter-arrival gap over 12 s, where all three earlier
elicit arms showed clean 20–25 s gaps between runs. The gaps were filled by the
second socket. It was recorded as unexplained rather than guessed at, and this
is the explanation.

## Free, because the window was armed before the restart

    19:59:58Z   socks 1 -> 0   stt_rx 21,379,866 -> 0
    20:00:00Z   socks 0 -> 1   stt_rx 0 -> 2,556

Confirms gx10-1's stated 19:59:58Z restart to the second, from the far end. Third
time tonight a window armed for one purpose has confirmed something else at no
cost — see `rotation2/README.md` for the 18:17 case.
