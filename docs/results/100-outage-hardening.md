# Task 100 Part F: the ambient Tier A rate (gx10-1, read-only, 2026-09-25 ~02:3xZ)

Store opened `file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`. No source
file changed, nothing restarted, no commit. Brain child pid 2275232, engine
container `qwen38-flash` up 2 days, RestartCount not touched.

Every `model_gateway` row in the window is `json_type(json)='text'` (32/32), so
every figure below `json.loads` twice. Columns selected by name; no `SELECT json`
printed to a transcript, no `turns.text`, no `partial`.

## F.0 The engine is at 127.0.0.1:18300

`ss -tlnH` + `curl -s http://127.0.0.1:18300/metrics | grep -c vllm:` -> 539
(127.0.0.1:11000 is not it; it 302s to `/`).

## F.1 Step 1 -- the bench's own contribution: ZERO rows to subtract

The bench never goes through the brain's gateway; it posts straight to the engine
with its own `httpx.Client`. So there is no bench row in `model_gateway` to
reconcile out, and the subtraction the brief asked for is empty:

    select count(*) from ledger where source='model_gateway'
      and ts>='2026-09-25T00:19:51' and ts<'2026-09-25T01:27:48';   -> 32

All 32 `tags.consumer` values are brain faculties (appraiser, turn, warm,
mind.predict, mind.preoccupation[.resolved_check], recall, recall.write). None
carries the bench's session id (`bench-style-94b`, from `rows-r3.json:meta`).

Two corrections to the brief:

* `style_bench_r3.py:812` is **not** a per-unit call. `counter = tier_a_counter(...)`
  is built ONCE and consumed once per ARM at start-up (`asm.align(counter)`,
  :833), 7 arms -> the 89 `POST /tokenize`. It is not a completion and it is not
  per unit.
* The bench's other non-arm traffic is `GET /v1/models` (192) and a large number
  of `GET /metrics` (`wait_idle` polls at 0.25 s plus an m0/m1 pair per send).
  None are completions.

## F.2 The consumer that owns the 525: perception's SEV describe

It is not in the gateway ledger because it does not use the gateway.
`perception/src/perception/sev.py:1342` `TierAClient` is a stdlib
`http.client.HTTPConnection` opened **fresh per call** (:1454) against
`PERCEPTION_SEV_URL` / `BRAIN_TIER_A_URL`. That is literally the progress
instrument's "fresh single-use connection".

The durable count is `perception.tick`'s `tick_summary.stage_counters.sev.described`,
incremented once per successful describe at `sev.py:2538`, *after the reply and
before any filter*; a failed call goes to `_drop("call_failed")` instead
(`calls_failed` delta = 0 in the window).

Reconciliation of the 525, window 00:19:51Z -> 01:27:48Z (68.0 min):

| source | count | instrument |
|---|---|---|
| perception SEV describe | **500** | `sev.described` delta (tick rows 00:20:24Z -> 01:27:27Z) |
| gateway Tier A: appraiser 9, turn 2, warm 2 | **13** | `model_gateway`, `tags.consumer`, `tier='a'` |
| subtotal | **513** | |
| counter-window slop (~54 s of the 68 min not covered by the two tick rows, at 7.4/min) | ~7 | |
| **reconciled** | **~520** | against the instrument's **525** |

Within ~1 %. The `perception.sev` **ledger rows** are 108, not 500: SEV writes a
row only when the describe yielded an event (`events`/`rows_written` = 105,
`filtered_non_event` = 380). **The ledger under-reports SEV's engine calls ~4.7x.**

Tier B (gx10-2, not this engine): gist 67, mind.predict 10, preoccupation 6.
`embed`: 3.

Independent bench-side check: `rows-r3.json` (q,p,i) deltas are 355x(1,1,1),
265x(2,2,2), 16x(3,3,3), 4x(4,4,4), 3x(5,5,5), 4x(6,6,6) -> **341 background
completions landed inside a bench request's own window**, consistent with ~500
ambient calls whose median duration is 3.9 s (`sev_event.call_ms` median 3936 ms,
max 11917 ms). 500 x 3.94 s = ~1970 s of 4077 s, i.e. the engine had an ambient
request in flight roughly **48 %** of the run. That, not the count, is why the
clean rate halved.

## F.3 Step 2 -- the same window the day before

68.0 min, 00:19:51 -> 01:27:48, both days.

| consumer | tier | 09-25 (R3) | 09-24 | change |
|---|---|---:|---:|---|
| perception SEV describe | A | **500** | **208** | **+292 (x2.4)** |
| warm | A | 2 | 49 | -47 |
| turn | A | 2 | 25 | -23 |
| appraiser | A | 9 | 11 | -2 |
| history_summary | A | 0 | 1 | -1 |
| enrolment_wake | A | 0 | 1 | -1 |
| **Tier A total on this engine** | | **513** | **295** | **+218 (x1.74)** |
| **rate** | | **7.55/min** | **4.34/min** | |
| perception gist | B | 67 | 60+2 abort | +5 |
| mind.predict | B | 10 | 5 | +5 |
| mind.preoccupation | B | 3 | 2 | +1 |
| mind.preoccupation.resolved_check | B | 3 | 0 | +3 |
| mind.intent | B | 0 | 10 | -10 |
| mind.reverie | B | 0 | 1 | -1 |
| recall + recall.write | embed | 3 | 35 | -32 |

Rate change, not caller change: **one** consumer rose, and it is the same
consumer, calling more often. The day-before figure is itself **4.34/min**, more
than double CLAUDE.md's "about two a minute".

`warm` 49 -> 2 is not suppression by the bench: `PeriodicWarm` holds with
`HELD_NO_VOICE` ("every %.0f s **while a voice session is open**",
`warm_loop.py:217-223, 486`). Ryan was silent; no voice session; the warm held.

## F.4 Step 3 -- the onset, from the data. The 00:14Z swap is REFUTED.

10-minute buckets of `sev.described` (reset-aware):

    09-24 22:30..23:10   3.0 3.0 3.0 3.0 3.0 /min
    09-24 23:20          7.3   <-- ONSET of this episode
    09-24 23:30..23:50   9.7 8.1 7.8
    09-25 00:00..01:10   8.3 8.8 8.7 4.7 7.0 9.3 8.2 9.3
    09-25 01:20..02:30   4.6 3.5 4.8 7.3 5.5 5.3 7.4 3.9

**Onset = between 23:10Z and 23:20Z on 2026-09-24 — 54 minutes BEFORE the
00:03-00:14Z Tier B swap.** The swap is refuted as the onset.

The other candidates are refuted too:
* **21:08:17Z brain restart**: the 21:00-21:10 buckets were already at 7.0/min,
  and SEV lives in the *perception* service (pid 78468), a different process that
  a brain restart does not touch.
* **01:54:01Z restart**: after the window.
* **The speech-box outage of 09-24 15:40-17:23**: `lowfire_failopen` = **0** in
  every bucket, including every outage bucket. The counter that would show
  round one's "[inferred] SEV's speech gates fail open" mechanism never moved.

And the regime is not new at all. `sev.described` first appears on the tick row
at **2026-09-19T05:35:08Z**; since then, ten-minute buckets at >= 7/min occur
**every single day**:

| day | buckets | max /min | p90 | median | buckets >= 7/min | first >= 7 |
|---|---:|---:|---:|---:|---:|---|
| 09-19 | 111 | 9.70 | 8.50 | 4.60 | 24 | 05:40 |
| 09-20 | 144 | 9.70 | 7.90 | 0.00 | 23 | 00:00 |
| 09-21 | 143 | 9.20 | 7.70 | 1.50 | 28 | 03:20 |
| 09-22 | 98 | 9.70 | 9.20 | 3.45 | 24 | 00:40 |
| 09-23 | 129 | 9.70 | 8.80 | 4.00 | 43 | 05:00 |
| 09-24 | 144 | 9.70 | 8.10 | 3.00 | 32 | 01:20 |
| 09-25 | 16 | 9.30 | 8.80 | 7.15 | 9 | 00:00 |

7.7/min is the **p90 of an ordinary day**, on every day the instrument has
existed.

## F.5 The mechanism, and the ceiling

`sev.trigger` is `motion` on 108/108 rows in the window (166/168 during the
outage window too). `described` tracks `fires_motion` 1:1 in every bucket
(500 vs 505 in the window; 208 vs 268 the day before). `COOLDOWN_S = 6.0`
(`sev.py:200`) is the rate limiter: **the design ceiling is 10/min**, and
`skipped_cooldown` was 17,568 ticks in the window. 500 describes against a
4080 s / 6 s = 680 ceiling is **74 % of the designed maximum**. The observed
all-time max of 9.7/min is that ceiling.

So the rate is not a loop, not a retry, and not a failure: it is SEV's motion
path running near its own cooldown for as long as something keeps moving in the
camera's view. Hours with nothing moving read 0.00-0.50/min (09-23 09:00-14:00,
09-24 09:00-14:00 are all 0.00).

## F.6 Live confirmation, with no bench and no outage

343 s sample, 02:30:43Z -> 02:36:26Z, `vllm:request_success_total` on
127.0.0.1:18300, plus `ss -tnpH` polled at 1 Hz:

* **58 completions in 343 s = 10.14/min** — *higher than the 8.4/min that
  results 94 round one called the outage signature*.
* client-side connection sightings to :18300: **155 `perception-tick` (pid
  78468), 1 `brain`**. 99.4 % perception.

## F.7 `RETRY_S = 300`: it fired, it is visible, and it is NOT this

It is real and it is in the ledger. `mind.predict` inter-arrival since the
21:08:17Z restart: 50 gaps, and they are 292-305 s on 46 of them. Tier B was
unavailable from **21:48:19Z to 00:13:19Z** and the ledger carries
**16 `mind.predict` + 6 `mind.preoccupation` `TierUnavailable`** rows plus one
`DeadlineExceeded` at 00:03:27.056Z (8001 ms — the swap beginning). After
00:13:19Z the errors stop: Tier B came back at the swap.

So `RETRY_S = 300` did exactly what Part E.3 specified, bounded at 12/hour per
faculty. But it is **Tier B**, 0.16 calls/min, and it contributed **nothing** to
the Tier A rate. It is not the cause and it is not excused — it is simply a
different tier.

## F.8 Verdict

**7.7/min is not a fault. The documentation is out of date.**

* The 525 is real and the instrument was right about the *number*; its
  attribution list was right only by accident, and the one consumer it could not
  see by connection shape is the one that owns 97 % of it.
* CLAUDE.md's "about two a minute" is a **mean over a bimodal distribution**
  (0.0-0.5/min with nothing moving, 7-10/min with sustained motion), not a
  healthy ceiling. The honest statement is: **ambient Tier A on gx10-1 is
  0.5/min idle and 7-10/min whenever SEV has continuous motion, capped at
  10/min by `COOLDOWN_S = 6.0`.**
* results 94 round one's **8.4/min "outage signature" is refuted as diagnostic**.
  The same rate occurs on every day with no outage, and `lowfire_failopen` — the
  counter its stated mechanism would move — is 0 through the outage.
* The gate was right to stay open. Nothing was broken.
* **What IS a finding**: 380 of 500 describes (76 %) were `filtered_non_event`,
  i.e. ~25 minutes of Tier A engine time in 68 minutes spent on calls that
  produced nothing. And SEV's engine calls are invisible to the only instrument
  anyone queries — the gateway ledger under-reports them 4.7x. A bench that
  needs a quiet engine cannot get one from the four-clause gate; it needs a
  presence/motion predicate, or SEV paused.
