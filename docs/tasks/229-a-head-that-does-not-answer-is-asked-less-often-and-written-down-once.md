# 229: a head that does not answer is asked less often, and written down once

Box: **gx10-1** (perception's head fetch; the store; the Pi link). Author: the
planning session, 2026-10-19 01:1xZ, on gx10-1's count during the antenna repair
(2026-10-18 01:11Z to 03:12Z) and Ryan's word tonight ("the robot is shut down for
now, but keep working"). Serves **`docs/architecture/personality.md` section 2.1**
(the room model's camera leg and its honesty about absence) and section 14's
rule. Third person throughout.

## The fault, measured (results 218 and gx10-1's 2026-10-18 readings)

`HeadFetcher.fetch` (`perception/ingest_head.py:660`, called once per pull at
`:1464`) writes one `swallowed_exception` ledger row per failed fetch at
`site=ingest_head.fetch`, with no backoff. While the head is ABSENT from the
network the failure is a `TimeoutError` and the timeout is the cadence: 23.75
rows a minute (1,939 rows in 77.9 minutes, 01:11Z to 02:28Z). While the head is
UP WITH NOTHING LISTENING the failure is a `ConnectionRefusedError` returned
instantly, so the loop runs at the 14 Hz pull rate: 759.7 rows a minute (18,630
rows in 24.4 minutes, 02:28Z to 02:53Z), rows 71 ms apart. The whole episode
wrote 35,328 rows in about two hours and stopped only because the box lost
power; a six-hour window would write about 8,550 rows absent and about 273,500
refused. The class and the site are identical on every row, so the rows carry
no information after the first. Tonight the Pi is switched off by Ryan's hand
for the night with perception running, which is the same episode again unless
something changes.

## Steps

0. **Re-read the premises** (`ingest_head.py:640-680` and the pull site at
   `:1455-1470`, the swallow-row writer and `SWALLOWED_SITES`, the camera leg's
   counters on `tick_summary` (`camera_ok`, `connection`, `frames_in`,
   `pull_hz`), and whether the pull loop has any pacing today), and count the
   rows since Ryan's shutdown tonight by hour and class as the baseline. Record
   any line that does not reproduce.

1. **The fetch backs off.** A failed fetch schedules the next attempt on a
   bounded exponential (the worker names the floor and ceiling; the ceiling in
   the tens of seconds, since a head that returns should be seen inside that),
   reset to the pull rate on the first success. AMENDED 2026-10-19 01:02Z on gx10-1's
   baseline: the two classes arrive as a SEQUENCE (refused while the Pi's OS is
   up with the app down, then timeout once it is powered off), so the worker may
   give them different ceilings if it names the reason in the results (the app
   can return in seconds; a powered-off head in minutes); the first wording,
   'one schedule, the difference is the network's', is withdrawn as a premise and
   left as the default where the worker sees no reason. The pull loop's other work (nothing else
   depends on the fetch, the worker confirms) is untouched.

2. **One row per transition, plus a counter.** The swallow row at
   `ingest_head.fetch` is written on the TRANSITION (the first failure after a
   success, with its class; the first success after failures, with the outage's
   length and attempt count), never per attempt; a counter on `tick_summary`
   (attempts, failures, the current backoff, the outage's start) carries the
   rest, so a census can read the outage's shape from two rows and one counter
   instead of thirty-five thousand rows. The two failure classes are kept
   distinct on the row (absent against refused), because they told two
   different stories on 2026-10-18.

3. **Tests.** A fetcher driven against a refusing endpoint for a simulated hour
   writes one transition row and a bounded number of attempts (the schedule's
   count), never one per 71 ms; against a timing-out endpoint the same; the
   first success writes the closing row with the outage's length; by
   reverse-apply the pre-fix fetcher writes a row per attempt (the live defect,
   a count asserted). The replay arm on gx10-1 (perception is in the span).

4. **The publish read**, which tonight provides for free: with the Pi still
   off, the swallow rows per hour at `ingest_head.fetch` before and after the
   restart, with the counter's shape beside them; and when Ryan switches the
   robot back on, the closing transition row with the outage's length, and the
   first frame's age.

## Baseline (gx10-1, 2026-10-19 00:5xZ, before the stop)

His shutdown dates by the rows to 00:52:59.550Z (one `ConnectionResetError`, the
transition itself); refused phase 626 rows over 47.855 s (13.08 a second, 785 a
minute); absent phase 52 rows over 132.430 s (0.39 a second, 24 a minute); the
2026-10-18 figures (759.7 and 23.75) reproduce. All-time at the site 38,969 rows
since 2026-10-01T22:52:34Z (37,072 refused, 1,516 timeout, 372 OSError, 9 reset).
Step 2's rule would have written 2 rows tonight where the live code wrote 678.
Perception stopped 00:56:03.340Z (cgroup gone; 0 rows at or after the stop).

## Acceptance

Results 229 with the baseline count, steps 1 to 3 landed with the reverse-apply
red, the replay line, the publish read, and the 2.1 audit row annotated in the
same push as the code. FULL receipt (perception), announced to gx10-2 with its
tree and due time. Order on gx10-1: inside 227's window if the receipt has not
launched (both are perception, one FULL receipt), else immediately after 227 and
before 225; meanwhile perception is STOPPED while the Pi is off (ruled 2026-10-19
01:1xZ), restarted in the ordered form when Ryan says the robot is back.

LANDED, LIVE AND MEASURED 2026-10-19 06:15Z (gx10-1): on origin at 45ca4ab8 with 227 (gates227c FULL green, the receipt's +400 clock arm having found and fixed `outage_since` recomputed per read); live 06:11:10Z. Step 4 BOTH HALVES WITH THE CONTROL: before, one Pi-off episode 03:48:00Z to 06:10:56Z on the old tree, 3,525 rows in 141.9 min (24.83 a minute; TimeoutError 2,702, OSError 675, ConnectionRefusedError 149), 0.38 ticks a second against `pull_hz` 14.0; after, 06:11:10Z to 06:12:10Z with the Pi still off, `head_fetch` attempts 8, skipped 437, failures 8, `backoff_s` 30.0 at the `unreachable` ceiling, `outage_since` stable at 06:11:13.343Z, 1 swallow row (the OPEN transition), 7.40 ticks a second; `attempts + skipped` 445 against ticks 444, the declared bound; the control passed (12 perception rows on the same socket since the restart, `attempts` climbing). The closing transition row waits on his power-on. The deviation's cost, gx10-1's: 3,537 junk rows for the controlled before/after (0.16 percent of the ledger). RESULTS 229 AND THE 2.1 AUDIT ROW ARE OWED; nothing above is a record until they exist.

DONE 2026-10-19 06:49Z: results 229 (694 lines) at origin a5990a56; the 2.1 row at origin is 230's (gx10-2's landing), 229's measurement recorded in results; the closing transition row OWED on his power-on.
