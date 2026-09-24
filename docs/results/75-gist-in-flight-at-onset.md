# Results 75: a gist in flight at voice onset costs the first clause +814 ms

Box: **gx10-1** (DGX Spark, Ubuntu 24.04 arm64). Raw under `bench/75/gx10-1/`
and `bench/75/gx10-2/`. Part A is commit **`fca272ff`** (2026-09-23 22:12:05Z),
Part B is commit **`9bad59b9`** (2026-09-23 23:00:20Z).

Written **2026-09-24 04:5xZ** (`date -u`, this box), HEAD `1f5c4644`. The tree
carried a modified `uv.lock` (another agent's, concurrent) at 04:48Z and was
clean but for this untracked file at 05:0xZ — `git status --porcelain`, read
twice. **This file is a write of the record only**: no code, knob, service or
commit was touched producing it, and nothing here is committed by this write.

**Why it exists, in the repo's own words.** *"A result that exists only in chat
does not exist, and neither does one that exists only in a commit, a test file
or a gate file: the results file is the record."* Task 75's findings lived in
`bench/75/gx10-1/` and in two commit messages for sixteen hours. On 2026-09-24
04:31Z gx10-2 **refused to restate the +814 ms** in a summary because it had no
results home, and was right to.

---

**What this file establishes.**

1. **Part A (measured 2026-09-23, commit `fca272ff`).** A `perception.gist`
   call in flight at a reply's first synthesis request costs clause 0's
   time-to-first-byte **+814 ms at p50 and +2,864 ms at p90** — in-flight
   n=12 p50 1,395.5 ms against clear n=565 p50 581.6 ms. Three independent
   re-derivations, a power line written before the arms were read, and an
   exposure of **1 reply in 48**.
2. **Part B (built 2026-09-23, commit `9bad59b9`, live 23:01:11Z).** The
   in-flight call is aborted at voice onset by **shutting the client socket**,
   and the probe's third leg was rebuilt on a signal that did not previously
   exist (`state.voice.speaking`). The instrument gx10-2 and I both named for
   verifying the abort **cannot work**; the one that does is a lower bound.
3. **A mechanism correction, twice.** Part A's account of *why* eight gist
   calls started inside replies was half wrong; Part B corrected it on
   2026-09-23 and task 79 established its full shape on 2026-09-24. Both
   readings are kept below, in order, with their dates.
4. **B.4 is owed.** The publish half is done; the re-read half is not, and the
   partial re-read taken while writing this file is **underpowered by a factor
   of about fifty** and settles nothing.

**Conventions.** Every number carries the command or query that produced it.
Bench sessions are excluded by `session_id` before anything is counted and are
named in §2.1. `runs.state` is UPPER CASE. The store is read at
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`, `uri=True`,
throughout. **No transcript, clause text or turn text appears anywhere in this
file** — lengths, ids, stamps, counts and durations only.

---

## 1. The question and the predicate

A `perception.gist` call is one Tier B request a minute (`GIST_EVERY_S 60.0`,
free-running on `time.monotonic`, re-anchored on every perception restart —
task 74's join, handoff 2026-09-23 11:30Z). `SpeechProbe` (task 36 B) already
stops a gist **starting** while a run is queued or streaming. What it cannot
stop is a gist **already in flight** when Ryan's reply begins, and that is what
Part A measures.

**A.1's predicate, as the brief wrote it** (`docs/tasks/75-gist-in-flight-at-onset.md:72-77`):
gist `started_at` .. `started_at + call_ms` overlapping clause 0's
`t_request` .. `t_first_chunk`.

**The headline uses the stricter of two rules, and both were computed.**
`gist_inflight.py` reports an *instant* rule (a gist window covering the
request instant) and the brief's *overlap* rule side by side. The commit's
headline is the instant rule. Read on 2026-09-24T04:47Z:

    instant rule : in flight n=12  clear n=587   p50 1395.5 vs 581.8  delta +813.7 ms
    overlap rule : in flight n=13  clear n=586   p50 1360.6 vs 581.8  delta  +778.8 ms

    $ python3 bench/75/gx10-1/gist_inflight.py     # both blocks, "[instant rule]" / "[overlap rule]"

**The disagreement is recorded rather than smoothed**: the brief specified the
overlap rule, the commit headlines the instant rule, and the two differ by one
reply and ~35 ms at p50. Neither changes the conclusion.

---

## 2. Part A — the cost, 2026-09-23 22:12Z (`fca272ff`)

### 2.1 The population, and what was excluded

    $ python3 bench/75/gx10-1/gist_inflight.py     # == CONTROLS == and == POPULATION ==

Re-run 2026-09-24T04:47:10Z:

| control | reading |
|---|---:|
| `ledger` rows all-time | 583,523 |
| `tts_trace` rows all-time | 1,958 |
| `tts_trace` `audio_end` session `reachy` | 1,180 |
| `gist_call` rows all-time | 13,551 |
| `gist_call` with `started_at` **and** `call_ms>0` | 13,509 |
| `gist_skipped` rows all-time | 432 |
| `gist_call` span | 2026-09-13T23:15:54.814Z .. 2026-09-24T04:46:40.008Z |

**A reader returning zero is shown rows it must find first.** That is what the
control block is for, and it is the reason the eight-call result below is
believable as a count rather than as an empty query.

**Bench sessions, named and excluded.** Every Part A and Part B reader filters
`json_extract(json,'$.session_id')='reachy'` before counting. The other
sessions in `tts_trace`, with the count each contributes, are:

    $ python3 -c "..."   # SELECT json_extract(json,'$.session_id') s, count(*), min(ts), max(ts)
                         #   FROM ledger WHERE json_extract(json,'$.event')='tts_trace' GROUP BY s

    reachy          1797   2026-09-07T10:20:08.352Z .. 2026-09-24T03:10:07.065Z
    bench19-speak    151   2026-09-07T10:18:27.575Z .. 2026-09-13T23:37:40.517Z
    t21b8              6   2026-09-07T20:17:25.718Z .. 2026-09-07T20:33:41.637Z
    t21b2              4   2026-09-07T15:02:47.002Z .. 2026-09-07T15:05:50.570Z

**Six of the `bench19-speak` traces fall inside the gist era** (`ts >=
2026-09-13T23:15:54.814Z`); `t21b8` and `t21b2` contribute none. All six are
excluded by the session filter, not by a value filter.

Population after the two era filters (`outside_gist_era` 549, `no_gist_nearby`
32 — a reply more than 180 s from any gist start is a window where the gist was
not running):

    usable first-clause replies: 599      (at fca272ff: 577)
    head-trim ON 28 / OFF 571
    span 2026-09-13T23:21:13.134Z .. 2026-09-24T03:10:07.065Z

### 2.2 The power line — written before the arms were read

This is recorded first because the project has an explicit rule about an arm
whose negative could not have confirmed anything. `gist_inflight.py` prints it
**above** the comparison block for that reason.

    $ python3 bench/75/gx10-1/gist_inflight.py     # == POWER LINE (written before the arm values are read) ==

| | at `fca272ff` (2026-09-23 22:12Z) | re-run 2026-09-24T04:47Z |
|---|---|---|
| metric | clause 0 `t_engine_first_byte_ms − t_request_ms` | same |
| clear arm | n=565, sd **322.9 ms** | n=587, sd **317.0 ms** |
| in-flight arm | n=12 | n=12 |
| MDE in means, two-sided α=0.05, power 0.80 | **264 ms** | **259 ms** |
| n per arm to test A.2's own 100 ms threshold | **164 in-flight replies** | **158** |

**What the arm could and could not have shown.** At the measured exposure of
1 in 48, 164 in-flight replies is **months of Ryan's traffic**. So this
population *cannot* test A.2's 100 ms stop threshold, and **a null would have
been reported as underpowered, not as a null**. It did not come back null: the
effect is ~3× the MDE at p50 and ~11× at p90. The MDE formula is
`2.8016 · sd · sqrt(1/n1 + 1/n2)` (`gist_inflight.py`), the sd is the clear
arm's population sd.

### 2.3 The table

    $ python3 bench/75/gx10-1/gist_inflight.py     # == A.2 first-byte cost, ms [instant rule] ==

**At `fca272ff`, 2026-09-23 22:12Z** — the figures the commit message and
invariant 8b carry:

    IN FLIGHT  n= 12  p50 1395.5 ms  p90 3475.5  max 7110.7
    CLEAR      n=565  p50  581.6 ms  p90  611.7  max 5532.6
    delta            +814 ms p50, +2864 ms p90

**Re-run 2026-09-24T04:47:10Z**, same script, same store, larger clear arm:

    IN FLIGHT  n= 12  p50 1395.5  p90 3475.5  max 7110.7  mean 2076.1
    CLEAR      n=587  p50  581.8  p90  611.8  max 5532.6  mean  636.0
    delta            +813.7 p50, +2863.7 p90

The in-flight arm is **byte-identical** across the two reads: no reply has
entered it since 2026-09-23T08:24:01.120Z. The clear arm grew by 22 and moved
its p50 by 0.2 ms. **The headline reproduces.**

The twelve, one line each (ids and stamps only —
`gist_inflight.py`'s last block):

| reply `ts` | run | first byte | gist ms left | emit |
|---|---|---:|---:|---|
| 2026-09-14T06:36:10.301Z | `rd73c4e12569d` | 645.6 | 30 | end_of_stream |
| 2026-09-14T20:31:21.081Z | `r67c4cf0ddc14` | 2100.3 | 1480 | boundary |
| 2026-09-15T02:15:14.419Z | `r20cfc0d87cdd` | 3475.5 | 3346 | boundary |
| 2026-09-16T01:30:17.600Z | `r2a0504c188d2` | 735.3 | 110 | boundary |
| 2026-09-16T02:07:18.222Z | `rc820c4e0f112` | 2860.5 | 2236 | boundary |
| 2026-09-16T17:55:09.129Z | `rf78430890eb4` | 2199.6 | 1585 | boundary |
| 2026-09-19T01:50:44.475Z | `r9cdd676c22ee` | **7110.7** | 4955 | forced |
| 2026-09-19T04:10:52.768Z | `r31d3a73dd80a` | 792.3 | 176 | head_end |
| 2026-09-19T04:16:41.639Z | `r86f82ef547f7` | 1301.0 | 719 | end_of_stream |
| 2026-09-19T05:08:07.310Z | `r3691cfd3fe49` | 1395.5 | 776 | forced |
| 2026-09-21T06:41:46.810Z | `rcdc69bb5c405` | 936.1 | 319 | forced |
| 2026-09-23T08:24:01.120Z | `r861ac7c002bf` | 1360.6 | 730 | boundary |

**All twelve predate the head trim** (live 2026-09-23 19:07:21Z, off again
22:52:13Z), so the finding has not been re-confirmed under any later knob
state. First byte is measured before any trim, so it *should* be
configuration-invariant — that is an argument, not a measurement, and it is
recorded as one.

### 2.4 The three independent re-derivations

They exist because **the first pass agreed with the hypothesis**, which is the
condition under which this project requires a second route.

    $ python3 bench/75/gx10-1/gist_inflight_b.py   # R1, R2, R3
    $ python3 bench/75/gx10-1/gist_c.py            # the 2x2 and the matched pairing

**R1 — the field swap.** The gist window rebuilt from `at − call_ms` instead of
`started_at + call_ms`: a different pair of fields on the same row.

    started_at + call_ms   in-flight n=12 p50 1395.5 | clear n=587 p50 581.8 | delta +813.6 ms
    at - call_ms           in-flight n=12 p50 1395.5 | clear n=587 p50 581.8 | delta +813.6 ms
    |start_from_at - started_at|  p50 0.3 ms  max 335.9 ms  n=13509

`fca272ff` reported **+813.9 ms** for this arm; the re-run reads **+813.6 ms**.
Same twelve replies, a larger clear arm.

**R2 — the placebo.** The same test with the whole gist grid shifted. If "in
flight" is doing the work, a shifted grid must be null.

    shift  -40 s  n=  9  delta  -8.3 ms      shift  +30 s  n= 28  delta  -5.6 ms
    shift  -20 s  n= 25  delta  -7.7 ms      shift  +40 s  n= 32  delta +10.6 ms
    shift  -10 s  n=  8  delta  +5.3 ms      shift +180 s  n= 33  delta  +5.1 ms
    shift  +10 s  n= 22  delta  +4.9 ms      shift +3600 s n= 50  delta  -2.4 ms
    shift  +20 s  n= 18  delta  -2.4 ms

Nine shifts, all inside **±11 ms**, against a real effect of +814. `fca272ff`'s
wording — "nine placebo grid shifts are null inside +/-11 ms" — reproduces
exactly.

**R3 — the confound, which is real.** The `SpeechProbe` yield means a gist can
only be in flight if the robot had been quiet, so the in-flight arm is made of
**conversation openers**. Silence-before, in-flight p50 **200.7 s** against
clear p50 **36.0 s** (`gist_inflight_b.py`, R3) — the confound is present and
large. Matched nearest-neighbour on silence-before, three clear controls per
in-flight reply (`gist_c.py`):

    paired diffs n=12   median +807.0 ms   positive 12/12   sign test two-sided p=0.0004883

`fca272ff` reported **median +802 ms, 12 of 12, p=4.9e-4**. The re-run reads
**+807.0 ms**, same sign count, same p (the control pool grew; the sign test
depends only on n=12).

Two supporting tests, kept distinct because their p-values are similar and a
reader must not conflate them:

* **Fisher on the tail** (`gist_c.py`): first byte > 1000 ms — in-flight
  **8/12**, clear **24/587**, two-sided **p=1.15e-08**. In-flight is 2.0 % of
  replies and **25 % of that tail**. `fca272ff` reported **p=1.5e-8** at the
  smaller population.
* **Mann-Whitney over the whole population** (`gist_inflight_b.py`): n=12/587,
  z=+5.63, **p=1.823e-08**; restricted to silence ≥ 120 s, n=6/212, z=+3.88,
  p=1.049e-04. This is a *different test* from the Fisher above and is not the
  figure the commit quoted.

### 2.5 The margin cannot see this, and says so

The boundary margin of the task-71 addendum is
`audio_N + pause_N − (t_first_chunk_{N+1} − t_first_chunk_N)`. A slow first
byte on clause 0 moves `t_first_chunk_0` **later**, which shrinks the gap term
and **raises** the margin. So the in-flight arm scores *better* on that metric
for exactly the reason it is worse for the listener.

    $ python3 bench/75/gx10-1/gist_inflight.py   # == A.2 boundary margin into clause 1, s ==
    boundary margin  IN FLIGHT n=4 p50 1.3217 s   CLEAR n=430 p50 0.8555 s

Invariant 8b carries **+1.32 s against +0.84 s p50**; the re-run reads 1.3217
against 0.8555 (the clear arm's p50 has moved 11 ms with 22 more rows). The
script prints these to one decimal — the two-decimal figures in 8b come from
the same pass at higher precision and reproduce.

**Time-to-first-audio and the boundary margin are different quantities and the
second is not a proxy for the first.** The whole measurable harm here is the
pause before the robot starts speaking, not the seam between clauses.

### 2.6 The exposure — 1 in 48, and why that is the number that matters

A large per-event cost with a small collision rate is a small expected cost.
The rate is therefore part of the finding, not a footnote.

    $ python3 bench/75/gx10-1/gist_a3.py

    gist calls n=13509  call_ms p50 3598  p90 4734  max 10906
    era 245.5 h; calls/hour 55.0 (a 60 s grid would give 60.0)
    DUTY CYCLE = sum(call_ms)/wall = 5.58%  -> naive exposure 1 reply in 17.9

| | value | source |
|---|---|---|
| phase-free expectation | **1 in 17** (re-run 1 in 17.9) | duty cycle, `gist_a3.py` |
| measured, live | **1 in 48** (12 of 577 at `fca272ff`) | `gist_inflight.py`, instant rule |
| measured, re-run 2026-09-24T04:47Z | **1 in 49.9** (12 of 599) instant; **1 in 46.1** (13 of 599) overlap | same |
| removed by the `SpeechProbe` yield | **≈64 %** (1 − 17.9/49.9 = 64.1 %) | the two above |

The brief's original expectation was 1 in 15; **the amendment to 1 in 48 is
Part A's, and it is the figure that turns +814 ms per event into a rare one.**

**One figure here has no reproducible command.** `fca272ff` reports a
**400-shift permutation null** — "mean 33.1 against an observed 12, and 0 of
400 shifts at or below it". **No script in `bench/75/` performs a 400-shift
permutation**: `gist_inflight_b.py` does nine fixed shifts (§2.4 R2) and
`partB_replay_probe.py`'s `RUNLIM=400` is an unrelated row limit. Recorded as
**a figure with no reproducible command**, not smoothed over. What *is*
reproducible is the duty-cycle expectation (1 in 17.9) and the observed 12,
which carry the same conclusion by arithmetic.

### 2.7 The eight after-FINAL starts

The brief's claim that "no gist starts during a reply, by construction" is
**FALSE**.

    $ python3 bench/75/gx10-1/gist_a3.py   # == A.3 ==
    A.3 gist calls overlapping a reply at all : 23   (20 by gist_inflight.py's narrower window)
    A.3 gist calls that STARTED inside one    : 8

All eight, with the id of the reply they started inside and how far in:

| gist `started_at` | call ms | run | into reply | of |
|---|---:|---|---:|---:|
| 2026-09-14T02:59:18.461Z | 7498 | `ra86f3bcc073c` | 0.5 s | 10.2 s |
| 2026-09-14T06:40:04.670Z | 4926 | `r218f83b7e048` | 1.3 s | 2.9 s |
| 2026-09-14T08:10:27.224Z | 7301 | `r27c6c19315ac` | 1.2 s | 9.6 s |
| 2026-09-14T15:46:25.239Z | 4776 | `r2744f071bde9` | 3.2 s | 3.9 s |
| 2026-09-16T03:24:16.147Z | 3880 | `rf0747dfd2bf2` | 3.0 s | 4.2 s |
| 2026-09-18T20:02:06.703Z | 4180 | `r6a6fd78a0a0d` | 0.6 s | 3.6 s |
| 2026-09-20T20:46:30.895Z | 6086 | `r1165ecb351a6` | 3.5 s | 5.9 s |
| 2026-09-21T22:11:26.056Z | 4768 | `rb56a15040c46` | 2.2 s | 4.7 s |

Every one is `drive=False driven=True reason=audio_end` — the robot's own
driven path. **B.1's abort-on-onset does not reach them, because they start
after onset**; they are the window Part B.2's third leg exists to cover.

---

## 3. Part B — the abort, 2026-09-23 23:00Z (`9bad59b9`)

Receipt: **5930 passed, 12 skipped, 13 deselected, 1 xfailed, exit 0, 268.28 s**,
clean tree; reconciles 5904 + 26 (8 gist-yield, 2 speech-outcome, 16 mirrored
row-key names the parametrised agreement test picks up).

### 3.1 B.1 — the abort is a socket shutdown, not a close

`TierBClient` gets the cancel seam `sev.TierAClient` has run since task 54 B.3:
`abort()` performs **`sock.shutdown(SHUT_RDWR)`**, *not* `close()`, which would
drop the fd under the thread sitting inside `getresponse()`. The disconnect
constraint was checked rather than assumed: `http.client` publishes
`conn.sock`, `shutdown` puts a FIN on the wire, and that FIN is uvicorn's
`http.disconnect` (`bench/75/gx10-2/FINDINGS.md`, reading vLLM 0.28.0 in
gx10-2's venv: `api_utils.py:51-93` races the handler against
`listen_for_disconnect`, `async_llm.py:616-624` aborts on `CancelledError`,
`:749-761` reaches `EngineCore` so the scheduler releases the slot).

**The aborted call is recorded on a `gist_call` row, not a `gist_skipped`
one** — the slot *was* taken and a request *was* sent, and a row saying
"skipped" would make the cadence unreadable (`gist.py:239-245`). Its `reason`
is `aborted_for_voice`, the same designed-abort vocabulary the quiet gate
already excludes from engine-side errors; `ok` is false and `error` is None —
the call produced nothing and nothing was wrong. The `abort` block carries
`started_at`, `abort_at`, `elapsed_ms`, `client_aborts` and the onset row
(`gist.py:1135-1177`), which is what a `/metrics` read on the other box is
bracketed against. **The slot is not retried**: `_next_slot_at` was already
advanced when the job was handed over, so the grid does not shift and no burst
follows a reply (`gist.py:1252-1259`).

### 3.2 The verification instrument — the one named cannot work, and the one that does has a bound

**Named, and wrong.** gx10-2's precondition read
(`bench/75/gx10-2/FINDINGS.md`) proposed
`vllm:request_success_total{finished_reason="abort"}`, "currently 0.0 — a clean
baseline that only an engine-reached abort moves", and gx10-1 relayed it. It is
**registered but never incremented on a client disconnect**:
`AsyncLLM.abort` pops the output processor's state at `async_llm.py:757`
*before* telling the engine core at `:758`; `process_outputs` then finds
`req_state is None` and `continue`s at `output_processor.py:631-633`, **ahead
of** the `IterationStats` update at `:636`.

**And it was already measured, before task 75 was written.** Results 54 D.2
(`docs/results/54-no-describe-in-flight.md:1215-1245`), baseline scrape
21:25:36.242Z → a known abort at 21:25:38.318Z → second scrape 21:25:46.326Z:

    request_success_total{finished_reason="stop" }  1439.0 -> 1441.0
    request_success_total{finished_reason="abort"}     0.0 ->    0.0

across an abort the engine demonstrably performed — its own occupancy poll
shows the request dropped **114 ms after the shutdown** (`(off_s, running,
waiting)` `[1.212, 2.0, 0.0]` → `[2.19, 1.0, 0.0]`) while `stop` moved by 2 in
the same window, so the metric was live and simply blind. That file's own
sentence about the proposed baseline: *"A zero that cannot distinguish those
two is a check that cannot fail."*

**THE INSTRUMENT THAT DOES MOVE**, from the same section:

    vllm:time_to_first_token_seconds_count  -  vllm:request_queue_time_seconds_count

a TTFT observation that never became a finished request. Two conditions, both
of which change what it means:

* **Read with the engine idle at both scrapes** — `vllm:num_requests_running`
  and `vllm:num_requests_waiting` both 0 — or an in-flight request inflates it.
* **IT IS A LOWER BOUND, AND IT IS BLIND TO ANY ABORT THAT LANDS BEFORE THE
  FIRST TOKEN.** There is no TTFT observation to strand, so such an abort
  leaves no trace in any counter. For a 306-prompt-token gist call fired at
  voice onset that is **the common case, not a corner** — so **a zero on this
  instrument is not a refutation of the abort**, and B.4 must say which regime
  each abort landed in. Results 54's own test was built to abort *after* three
  content deltas precisely because that is the case this counter can see.

Level on gx10-2 at its correction (`bench/75/gx10-2/FINDINGS.md`):
3,615 − 3,613 = **2**. Both terms are now in the 1 Hz record as
`tierb_ttft_count` and `tierb_ttft_minus_queue`, with `tierb_running` /
`tierb_waiting` on the same row supplying the idleness condition; the daily
contention summary of 2026-09-24 04:20Z reports "the gist abort floor level 3
to 5 with increment 2".

**A cross-box caveat that is not closed.** Those readings are gx10-1's Tier A
engine; gx10-2's Tier B is a different container at vLLM 0.28.0. The code path
cited is the same one results 54 read, the two boxes have not been shown to
differ, and **until they are, the earlier measurement is the one with a number
behind it**.

### 3.3 B.2 — the third leg, and a signal that did not exist

**Nothing perception could read carried the robot's own speech state.**
`speech_onset`'s writer explicitly excludes the tail; `tts_trace` is written
only at the end; `floor.FLOOR` and `VoiceSession` are in-process. So one was
built: **`state.voice.speaking`** (`row_keys.SPEAKING_STATE_KEY`,
`brain/speaking_state.py`), carrying `VoiceSession._speech_pending()`
**verbatim** — the predicate `_maybe_finish_turn` itself turns on, not a
reimplementation — published on the three edges the session already owns,
write-on-change.

Perception reads it through `gist.speaking_verdict` (`gist.py:343`), whose
skip reason is `REASON_SPEAKING = "reply_speaking"`, replacing
`REASON_UNSPOKEN = "reply_unspoken"` — *"nothing writes it any more"*
(`gist.py:230-237`). The verdicts on a not-busy read are named so a reader can
tell "the gateway says it is quiet" from "there is no gateway":
`no_row`, `schema`, `ceiling`, `writer_gone`, `quiet`, `speaking`.

**Every failure direction reads NOT BUSY except a store read that raises**, and
a ceiling is what makes that safe in the other direction: a gateway killed
mid-reply never writes its falling edge, and `_skip_slot` has no starvation
floor, so a row that could stay busy for ever would silence the scene gist for
ever. Results 79 §2 records the deliberate contrast: its own fix
**fails to NULL**, because there a wrong default costs the truth about a reply
permanently, where here it costs one gist call.

Rejected, with reasons recorded in the commit: `turns`/`speech_outcome` (the
fault itself, §4), a `tts_trace` open/close scan, an HTTP read of the brain
(the gist tick thread would block on the brain's event loop exactly when the
robot is speaking), and overloading `speech-onset.json` (would extend SEV's
hold across the 30 s p95 tail its own docstring forbids).

### 3.4 Seen to fail first

`bench/75/gx10-1/seen-to-fail-b2.txt`, run 2026-09-23T22:31:31Z on `fca272ff`
plus the two new reason constants only, so the new tests reach their assertions
instead of dying on an `AttributeError`:

    $ uv run pytest -p no:randomly tests/rules/test_perception_gist_yield.py \
          -k 'sequence or still_coming'
    FF                                                                       [100%]
    AssertionError: a turn marked spoken is not a reply that has been spoken
    assert 1 == 0   # GistCounters(ticks=1, handoffs=1, ...)

**The eight calls are the fixture**, and the second test walks one reply
through FINAL-with-audio-outstanding as a *sequence* rather than as a set of
predicates, because every one of the eight happened in a state no
single-predicate test builds: run terminal, turn row written and already
carrying an outcome, audio still being made.

### 3.5 The publish — perception restart at the gate, with the step line

From the handoff entry of 2026-09-23 23:03Z:

| step | reading |
|---|---|
| brain restarted | **2026-09-23T23:00:39Z**, pid **3026082**, gate **76 / 5 / 3 / none**, last turn 22:55:25Z |
| perception restarted | **2026-09-23T23:01:11Z**, pid **3026863** |
| first gist calls under the new leg | 23:00:58Z and 23:01:17Z |
| abort knob | `PERCEPTION_GIST_ABORT_ON_VOICE` — **on by default** (`gist.py:264`) |

**The order matters and is part of the step**: the brain must restart *before*
perception, or the new leg reads a missing state row as NOT BUSY — today's
behaviour, not a new failure, but it is the guard the gist would otherwise
lose.

**A PROCESS SLIP OF OUR OWN, ON THE RECORD.** The earlier restart at
**22:52:13Z** (taken to turn the head trim off) published task 75 B's
**uncommitted** code from the working tree before its whole-tree run —
`state.voice.speaking` written by pid 3013432 at 22:56:44Z proves it. The suite
passed at 22:59 **on that code**, which is the wrong standard. The gate and the
knob were checked; `git status` was not. Recorded as a crossing of the
restart-is-a-publish rule.

---

## 4. The mechanism correction — what we said, and what is true

This is kept in the order it happened, with dates. The conclusion never moved;
the mechanism did, twice, and the difference decided the fix.

### 4.1 2026-09-23 22:15Z — the original premise (Part A and the brief)

> "`turns` and `speech_outcome` are set at FINAL, which is *before the audio
> ends*. A probe keyed on them cannot see the tail of a reply."
> — `docs/tasks/75-gist-in-flight-at-onset.md:106-108`, and `fca272ff`

**Half wrong.**

### 4.2 2026-09-23 23:00Z — the correction (Part B, `bench/75/gx10-1/partB-finding.md`)

`speech_outcome` is **not** set at FINAL in general: it is set at `_end_audio`,
after the last `_send_frames` of the reply, which is the correct instant. It is
set at FINAL on **exactly one path, and that path is the robot's**:
`driven.RunObserver.on_frame`'s terminal branch (`driven.py:368-382` at
`fca272ff`) calls `RECORDER.note_run_end` when `not self.audio_open`, and
`speech_outcome.py`'s `terminal` arm writes `'silent'`.

**On the live driven path the reply's first PCM arrives AFTER the run's
terminal**, so `audio_open` is False at the terminal and the branch fires on a
reply about to speak for seconds:

    $ python3 bench/75/gx10-1/partB_first_chunk_vs_final.py   # output in partB-queries.txt
    first chunk minus the run's terminal, all eight of Part A's calls:
    +0.410  +0.586  +0.482  +0.582  +0.515  +0.572  +0.567  +0.471  seconds

`audio.start` half a second later clears the recorder's in-memory `marked` flag
so `audio.end` will write again, but **the column reads `'silent'` from the
terminal until `audio.end` overwrites it with `'spoken'`** — on these eight,
**0.733 to 9.654 s** after the gist call started
(`partB_audio_end_vs_gist.py`). So the third leg asked *"is `speech_outcome`
NULL?"*, read `'silent'`, and answered *"this reply has been spoken"* about a
reply that had not yet made a sound. Every one of the eight.

**Ruled out with queries rather than reasoning:**

* **Not a deployment gap.** `REASON_UNSPOKEN` landed in `3759576f` on
  2026-09-13; the first `reply_unspoken` skip is 2026-09-14T02:21:14.367Z,
  **38 minutes before** the first of the eight (`partB_skip_reasons.py`).
* **Not a stamp race.** `started_at` minus the hand-off `ts` over all
  **13,208** `gist_call` rows: p50 **3 ms**, p95 6 ms, max 37 ms, **>1 s on
  none** (`partB_handoff_to_post.py`). The probe ran within ~5 ms of the
  instant on the row.
* **Not decidable from `turns` after the fact.** `set_speech_outcome` is a bare
  UPDATE and `turns` has no `updated_at`, so the probe's own predicate replayed
  against the rows reads `null_outcome_now=0` on all eight and **cannot tell
  "the leg failed" from "the outcome was already set"** (`partB_replay_probe.py`,
  `why_8.py`). It had to be settled from `tts_trace` stamps. That is why B.2
  adds the `speech_outcome_set` ledger row.

### 4.3 2026-09-24 00:0xZ — the full shape (task 79, `74eabaf0`, results 79)

Part B named a brain-side bug and **left it standing**: *"a reply is marked
`silent` in the corpus for the whole time it is being spoken, and permanently
if `audio.end` never arrives — the exact lie task 18's digest was built to
remove. The new stamp row makes it countable; nobody has counted it."*

**Task 79 counted it** (`docs/results/79-silent-while-speaking.md`,
`bench/79/gx10-1/`): **254 of 1,760 driven replies (14.4 %)** on the live
session over sixteen days, median **2.36 s**, once **20.3 s**, **763.2 s of
column-time**; every one of the 256 rows in `lied.csv` for the live session
carries `terminal_state = FINAL`.

And it sharpened the cause: **`audio_open` cannot tell *"no audio"* from
*"audio not yet"***, and on the driven path "not yet" is the normal case. **It
is a predicate fault, not a race** — nothing is mistimed, the wrong question is
being asked. The fix (`driven.py:432` at `74eabaf0`) asks
`VoiceSession._speech_pending` through a three-valued predicate that **fails to
NULL and never to `silent`**. Results 79 cites task 75 Part A's
**0.41 to 0.59 s** as the independently measured interval, and §4.3 of that
file records three further replies landing inside it.

**So the item Part B raised is discharged, by task 79, on 2026-09-24.** The
wrong reading of 2026-09-23 22:15Z stays above it, in its own words, because
that is how this project's results files are kept.

---

## 5. Invariant 8b — quoted, and one line of it is now superseded

`docs/rules/turn-latency-invariants.md:417-440` carries this work. **That file
is owned by a later commit and is not edited here**; it is quoted and checked.

> **WHAT THE MARGIN CANNOT SEE, 2026-09-23 22:xxZ (task 75 Part A).** The
> margin is `audio_N + pause_N - (t_first_chunk_{N+1} - t_first_chunk_N)`. A
> slow FIRST BYTE on clause 0 moves `t_first_chunk_0` later, which SHRINKS the
> gap term and **raises** the margin. [...] Measured: with a `perception.gist`
> call in flight at the first synthesis request, clause 0's first byte costs
> **+814 ms at p50 and +2,864 ms at p90** (in-flight n=12 p50 1395.5 ms against
> clear n=565 p50 581.6 ms), and the boundary margin on the same replies reads
> HIGHER than the clear arm (+1.32 s against +0.84 s p50). [...]
>
> Two figures from the same read that belong with it. The exposure is **1 reply
> in 48** live, not the 1 in 17 a phase-free calculation gives: the
> `SpeechProbe` yield already removes 64% of it, and a 400-shift permutation
> null puts the observed 12 below all 400 shifted grids (mean 33.1). And the
> claim that no gist starts during a reply is FALSE for **8 calls** that began
> 0.5-3.5 s into one, every one of them after the run reached FINAL while
> `spoken_ms` showed seconds of audio still to come -- `turns` and
> `speech_outcome` are written at FINAL, so a probe keyed on them cannot see
> the tail of a reply.

**Consistency check against what this file finds:**

| 8b says | this file finds | verdict |
|---|---|---|
| +814 p50 / +2,864 p90, n=12 vs 565, 1395.5 vs 581.6 | reproduces; re-run +813.7 / +2,863.7, n=12 vs 587 | **consistent** |
| margin +1.32 s vs +0.84 s p50 | re-run 1.3217 vs 0.8555 | **consistent** |
| exposure 1 in 48 against a phase-free 1 in 17; yield removes 64 % | 1 in 49.9 / 17.9 / 64.1 % on the re-run | **consistent** |
| 400-shift permutation null, mean 33.1, 0 of 400 | **no committed script performs it** (§2.6) | **not reproducible** |
| 8 calls, 0.5–3.5 s in, after FINAL | reproduces exactly (§2.7) | **consistent** |
| "`turns` and `speech_outcome` are written at FINAL, so a probe keyed on them cannot see the tail" | **superseded** by §4.2 and §4.3: written at `_end_audio` in general, at FINAL only on the driven path, where the branch writes `'silent'` | **inconsistent — owed** |

**The last line of the 8b block still carries the premise Part B corrected six
hours later.** The conclusion it supports is unaffected; the mechanism is
wrong. Correcting it is a dated edit to `turn-latency-invariants.md` and is
**owed** (§6).

---

## 6. B.4, and what is still owed

**B.4 as the brief wrote it** (`docs/tasks/75-gist-in-flight-at-onset.md:145-146`):
*"Publish: perception restart at the gate with the step line; A.1 and A.2
re-read after a day of Ryan's use, same queries, as the measurement."*

**The publish half is done** (§3.5). **The re-read half is not.**

### 6.1 The partial re-read taken while writing this file — and why it settles nothing

    $ python3 <scratch>/b4.py    # reads only; columns by name; no text-bearing field selected

Since the perception restart at **2026-09-23T23:01:11Z** (5.75 h of wall clock,
of which little is conversation):

| reading | value | query |
|---|---:|---|
| `gist_call` rows | **337** | `writer='perception.gist' AND $.event='gist_call' AND ts>=restart` |
| of those, `aborted` true | **2** | `... AND $.aborted IN (1,'true')` |
| `gist_skipped` `reply_speaking` (the new third leg) | **5** | `$.event='gist_skipped' GROUP BY $.reason` |
| `gist_skipped` `run_streaming` / `run_queued` | 3 / 2 | same |
| `gist_skipped` `reply_unspoken` (the retired leg) | **0** | same |
| replies (`tts_trace` `audio_end`, session `reachy`) | **17** | `$.session_id='reachy'` |
| of those, in flight at clause 0's request | **0** | instant rule, same reader as §2.3 |

The two aborts, with both ends of the window a `/metrics` read is bracketed
against:

    row 2026-09-24T01:06:23.497Z  started 2026-09-24T01:06:21.965Z  abort 2026-09-24T01:06:23.477Z  elapsed 1512.642 ms  reason aborted_for_voice
    row 2026-09-24T01:12:24.080Z  started 2026-09-24T01:12:21.991Z  abort 2026-09-24T01:12:24.051Z  elapsed 2060.008 ms  reason aborted_for_voice

**The zero in-flight proves nothing.** At the measured exposure of 1 in 48,
17 replies give an expectation of **0.35** collisions. A reader that counts 0
where 0.35 was expected has measured nothing, and this is recorded as such
rather than as "the abort is working". **The same population is the whole of
the re-read's power problem**: §2.2's power line says 158–164 in-flight replies
would be needed to test the 100 ms threshold, and B.4 is not close.

**The two aborts are the evidence that exists**, and they are **not yet
bracketed** against a gx10-2 `/metrics` read of
`time_to_first_token_seconds_count − request_queue_time_seconds_count` with the
engine idle at both scrapes. Elapsed 1.5 s and 2.1 s against a gist `call_ms`
p50 of 3,598 ms says each was aborted **mid-call**; whether either had reached
a first token — the regime question §3.2 raises — is exactly what the bracketed
read would settle, and it has not been taken.

### 6.2 A grouping predicate in the brief that does not do what it says

The brief says *"B.4's re-read groups on `head_trim_ms is None`"*. **That
predicate selects a code version, not a knob state.** The trim has been off
since 2026-09-23T22:52:13Z, yet the field is still written — as `0.0`:

    $ python3 -c "..."   # head_trim_ms value -> count, session reachy, since 2026-09-23
      0.0     23   first 2026-09-23T18:11:07.257Z
      490.0    1   first 2026-09-23T22:48:43.951Z
      580.0    1   first 2026-09-23T19:53:03.982Z
      710.0    1   first 2026-09-23T20:35:18.282Z
      750.0    2   first 2026-09-23T19:52:48.297Z
      970.0    1   first 2026-09-23T19:52:27.766Z
      None    50   first 2026-09-23T04:22:19.964Z

All **17** post-restart replies carry `head_trim_ms` non-null, and all 17 are
trim-**off** replies. **The trim-off predicate is `head_trim_ms IS NULL OR
head_trim_ms = 0`**, and a re-read that groups on `is None` alone will put
today's replies in the wrong arm. This is the shape of fault invariant 8b
already names: *a row that changes meaning under an unchanged name*.

For the record, the post-restart first-byte distribution (trim off, no
in-flight replies in it):

    n=17  p50 580.1 ms  p90 599.9  max 605.3

### 6.3 Owed, each with the instrument it needs

| owed | what is unmeasured | the instrument |
|---|---|---|
| **B.4's re-read** | A.1/A.2 over a day or more of use under the new leg; the in-flight rate and first-byte delta *after* the abort | the same three scripts, `gist_inflight.py` / `gist_inflight_b.py` / `gist_c.py`, unchanged, with §6.2's corrected trim predicate; needs ≈48 replies per expected collision |
| **the abort reaching the engine** | whether either 01:06 or 01:12 abort was seen by Tier B | `time_to_first_token_seconds_count − request_queue_time_seconds_count` on gx10-2, **engine idle at both scrapes**, bracketed on the row's `started_at`/`abort_at`; **a lower bound — a zero is not a refutation** |
| **the regime split** | how many voice-onset aborts land before a first token (where no counter can see them) | the `abort` block's `elapsed_ms` against Tier B's own TTFT distribution; the 1 Hz record's `tierb_ttft_count` |
| **invariant 8b's last line** | the superseded FINAL mechanism still stands in the rules file (§5) | a dated correction in `docs/rules/turn-latency-invariants.md`, owned by a later commit |
| **the 400-shift permutation** | the null quoted in `fca272ff` and 8b has no script | a committed permutation script, or the figure withdrawn in favour of the duty-cycle arithmetic |
| **gx10-2's mechanism** | results 72 B.5's account was not re-measured by task 75 | a gx10-2 arm re-run under the contention timer |
| **the twelve predate the head trim** | no in-flight reply exists under any later knob state | B.4's re-read closes this one too |
| ~~the `silent` corpus count~~ | **discharged 2026-09-24 by task 79**: 254 of 1,760 (14.4 %), 763.2 s | results 79 §4 |

**One reading that is now a positive, and belongs here.** The
`speech_outcome_set` stamp row B.2 added has logged **26 writes**
(2026-09-23T22:52:41.475Z .. 2026-09-24T03:10:07.064Z): 21 `spoken`, 4 `cut`
(`why='barge'`), 1 `silent` — and the single `silent` carries
`terminal='silent'`, a run that genuinely made no sound. **No FINAL terminal
has written `'silent'` since the stamp existed**, which is the shape task 79's
fix predicts.

    $ python3 -c "..."   # SELECT ts, $.outcome, $.why, $.terminal, $.run_id
                         #   FROM ledger WHERE $.event='speech_outcome_set' AND $.outcome!='spoken'

---

## 7. Faults of our own, collected

1. **The verification instrument we relayed cannot fail** (§3.2). gx10-2
   proposed `finished_reason="abort"` and gx10-1 passed it on as "a clean
   baseline"; results 54 had already read the source **and measured it
   0.0 → 0.0 across a real abort**. gx10-2's own correction says it plainly:
   *"a claim about this box's instruments should be checked against the results
   file that measured them before it is published, which is the repo's own rule
   and I did not follow it."*
2. **The Part A mechanism was half wrong** (§4.1 → §4.2), and the conclusion
   surviving is not an excuse: the mechanism is what chose the fix.
3. **A restart published uncommitted code** (§3.5) and the suite then passed on
   it, which is the wrong standard.
4. **A figure with no reproducible command** (§2.6): the 400-shift permutation
   null, quoted in a commit message and in the rules file.
5. **Part A's outputs were never committed.** `fca272ff` carries five scripts
   and no output file; every Part A number lived only in the commit message
   until this file. Part B did commit its outputs (`partB-queries.txt`), which
   is why §4.2's figures could be quoted directly.
6. **The brief's grouping predicate selects a code version, not a knob state**
   (§6.2).
7. **The record debt itself.** Results 75 did not exist for sixteen hours while
   its figures were being quoted across sessions; on 2026-09-24 04:31Z gx10-2
   refused to restate the +814 ms for that reason, which is the correct
   behaviour and is why this file exists.

---

## 8. Provenance

| what | where |
|---|---|
| Part A scripts | `bench/75/gx10-1/gist_inflight.py`, `gist_inflight_b.py`, `gist_a3.py`, `gist_c.py`, `why_8.py` (commit `fca272ff`) |
| Part B finding and outputs | `bench/75/gx10-1/partB-finding.md`, `partB-queries.txt`, `partB_*.py`, `seen-to-fail-b2.txt` (commit `9bad59b9`) |
| gx10-2's precondition read and its correction | `bench/75/gx10-2/FINDINGS.md` |
| the dead abort counter, measured | `docs/results/54-no-describe-in-flight.md:459-476`, `:1215-1245` |
| the `'silent'` fault counted and fixed | `docs/results/79-silent-while-speaking.md`, `bench/79/gx10-1/`, commit `74eabaf0` |
| the invariant entry | `docs/rules/turn-latency-invariants.md:417-440` (8b) |
| the brief | `docs/tasks/75-gist-in-flight-at-onset.md` |
| the dated session entries | `docs/HANDOFF-PLANNING-SESSION.md`, 2026-09-23 11:30Z / 22:15Z / 22:56Z / 23:03Z and 2026-09-24 04:31Z |

**Re-reads taken for this file** (all read-only, store opened `mode=ro`,
`uri=True`; no service, socket or process touched): the four Part A scripts
re-run unmodified at **2026-09-24T04:47:10–04:47:16Z**, and two scratch readers
for §6.1 and §6.2 whose SQL is printed beside their numbers. Where the re-run
and the commit disagree, both are printed and the disagreement is attributed to
the clear arm having grown from 565 to 587 rows.
