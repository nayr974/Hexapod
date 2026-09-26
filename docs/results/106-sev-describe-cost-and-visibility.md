# Task 106 Parts A, B and C.1 (READ half) — gx10-1, read-only

Written 2026-09-25 06:2xZ (`date -u`, this box). **No source file changed, nothing
restarted or signalled, no commit, no `git add`.** Store opened
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`, `uri=True`, throughout.
Scripts: `/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/106/`
(`series.py` `hourly.py` `idle.py` `a1.py` `a14.py` `a2.py` `a2b.py` `a2c.py`
`abortcost.py` `gap.py` `b1.py` `replay.py` `replay2.py` `attrib.py` `reg.py`
`mdelta.py` `gwday.py` `poll.sh`, 204 KB total).

**Corrected 2026-09-25 ~11:2xZ (records task).** Every script this file cites now
lives in the repo at `bench/106/gx10-1/`, under the same names, byte for byte and
unrun since. The scratchpad path above is where they ran, not where they are.
Two additions the list above omits: `load.py`, the counter-reset scan that chose
the epoch in "The window, and why", and `metrics_series.txt`, the derived table
`poll.sh` wrote and `mdelta.py`, `attrib.py` and `reg.py` read.
`bench/106/gx10-1/README.md` is the index.

**Privacy.** No `turns.text`, no `partial`, no scene text, no `SELECT json` on a
text-bearing source is in this file. Columns selected by name. `perception.sev`
and `perception.tick` rows are `json_type()='object'` (checked); every
`model_gateway` row in the window is `json_type()='text'` (1200/1200) and is
`json.loads`-ed twice. One environ read was taken, of five NAMED variables only,
from pid 78468.

**Processes, verified.** perception `MainPID=78446` (the `uv` wrapper), working
child **78468**, identified from
`/sys/fs/cgroup/.../perception.service/cgroup.procs`, not from a pattern. Unit
active since **2026-09-24 08:24:30Z** (21.7 h, no restart). brain child of
`MainPID=2866258`, unit active since **2026-09-25 05:59:37Z**. Engine
`127.0.0.1:18300`, model `qwen3.8-flash-next`.

---

## The window, and why

SEV's counters are cumulative **in the perception process** and reset on its
restart. Resets (from `described` decreasing on consecutive `tick_summary`
rows): 09-19 18:56, 09-19 20:07, 09-20 21:20, 09-22 ×5, 09-23 23:01,
**09-24 08:24:30**. So the chosen window is one counter epoch with no reset in
it:

> **09-24T08:25:33Z → 09-25T06:06:00Z, 21.669 h covered of a 21.674 h span.**

Why this one and not a calendar day:

* It is the **only** epoch since 09-19 with `calls_failed = 0` — the engine
  never dropped a SEV call in it. 09-19/20/21/22 carry 62 / 479 / 851 / 862
  failed calls (engine outages, tasks 54/55); a day in which a quarter of the
  calls failed is not a day's cost.
* It spans a full diurnal cycle: 7 h of an empty room, an evening, and a night.
* Tonight's contamination (four brain restarts, the Tier B swap, STT/TTS
  restarts, whole-tree test runs) is **brain-side and Tier-B-side**. SEV lives in
  perception, a different process. Measured, not assumed: SEV described 8 and 6
  times in the minutes spanning the 05:59:37Z brain restart (tick rows
  05:58:42 → 06:00:42, `described` 5413 → 5421 → 5427). A brain restart does not
  touch it.
* 09-21 was run as a cross-check and is in `series.py`'s output; it is rejected
  for the 851 failed calls.

**Splits that are real, and taken:** the room-empty stretch (08:25:33 → the
first `person.enter` at 15:36:27Z) against the occupied stretch; the gx10-2
speech-box outage 15:40–17:23Z; tonight 00:00–06:06Z. Numbers below.

---

## A.1 — the cost

### A.1.1 Describes per hour, and the non-event fraction (`hourly.py`)

Query: consecutive `perception.tick` / `tick_summary` rows (one per 60.0 s),
`json_extract(json,'$.stage_counters.sev.<k>')`, differenced, reset-aware.

| | |
|---|---:|
| describes | **5,463** in 21.669 h = **252.1 / h** (4.21 / min) |
| `filtered_non_event` | **3,925 = 71.8 %** |
| `filtered_camera_narration` | 235 = 4.3 % |
| `filtered_static_onset` | 3 |
| `filtered_ego_narration` | **0** |
| events (`sev_event` rows) | 1,300 = 23.8 % |
| emitted | 1,080 = 19.8 % |
| `calls_failed` | 0 |

Hourly, UTC: 08 306.6/h · 09–13 **0.0/h** (five consecutive hours, 0 describes)
· 14 25.0 · 15 230.8 · 16 460.3 · 17 322.7 · 18 163.9 · 19 280.8 · 20 471.6
· 21 236.8 · 22 223.8 · 23 393.6 · 00 466.6 · 01 377.7 · 02 442.6 · 03 413.6
· 04 448.6 · 05 287.7 · 06 491.5 (partial).

**Two regimes, by the room's own person rows (`idle.py`):**

| regime | minutes | describes | mean | minutes at 0 | max |
|---|---:|---:|---:|---:|---:|
| room EMPTY (08:25:33 → 15:36:27Z) | 431 | 258 | **0.60/min** | 356 (83 %) | 7/min |
| room OCCUPIED (15:36:27Z →) | 868 | 5,205 | **6.00/min** | 40 (5 %) | **10/min** |

79 minutes sit at exactly **10/min**, the `COOLDOWN_S = 6.0` ceiling. The ceiling
is reached, not approached.

**The non-event fraction is ~72 % in every regime and at every rate** (`b1.py`),
which is the finding that decides Part B:

| describes in the minute | buckets | describes | non-event % | emitted % |
|---|---:|---:|---:|---:|
| 1–2 | 86 | 137 | 80.3 % | 8.8 % |
| 3–4 | 218 | 722 | 70.4 % | 15.2 % |
| 5–6 | 167 | 934 | 73.2 % | 19.4 % |
| 7–8 | 211 | 1,602 | 65.5 % | 24.9 % |
| 9–10 | 221 | 2,068 | 76.1 % | 18.3 % |

No trend. The 76 % is **not** concentrated in the busy regime, so nothing that
throttles the rate removes it preferentially. Day splits agree: 09-19 80.9 %,
09-20 80.6 %, 09-21 69.5 %, 09-22 80.6 %, 09-23 74.5 %, 09-24 73.0 %,
09-25 73.2 %. The speech-box outage hour of 09-24 reads 73.6 % — the same.

**The trigger→call reconciliation is exact** for the epoch:
`fires_motion 5334 + fires_lowmotion 269 = 5603` and
`described 5463 + calls_failed 0 + clips_dropped 13 + skipped_speech 107 +
skipped_inflight 13 + held_assemble 7 = 5603`. Motion is **95.2 %** of all fires.

### A.1.2 The Tier A seconds they hold

Two instruments, because the brief's "the engine's own timing" does not exist
per request — `log_requests` is off and no snapshot existed before the day.

**(a) The engine's own histograms**, a **1,080 s** live window
06:07:35.520Z → 06:25:35.902Z, 19 scrapes of `127.0.0.1:18300/metrics`
(`poll.sh`, `mdelta.py`, read 06:26Z). 135 completions, **7.50/min**:

| `vllm:` metric | mean per request |
|---|---:|
| `request_prefill_time_seconds` | **1.700 s** |
| `request_decode_time_seconds` | **1.473 s** |
| `request_inference_time_seconds` | **3.172 s** |
| `request_queue_time_seconds` | **0.000 s** |
| `e2e_request_latency_seconds` | 3.291 s |
| `time_to_first_token_seconds` | 1.818 s |
| `request_generation_tokens` | ~30.3 |

**Engine busy fraction = inference_sum / window = 0.397.** The window was read at
240 s, 420 s, 540 s, 720 s, 840 s and 1,080 s and the per-request inference mean
moved 3.178 → 3.207 → 3.258 → 3.202 → 3.202 → 3.172 s; it is stable to ~1.5 %, so
the figure is not one scrape's accident.

Attribution in that window (`attrib.py`): the bracketing tick rows give **56 SEV
describes over 480 s (6.99/min)** and the ledger gives **5 Tier A gateway calls**
(all `warm`, `prompt_tokens` 17,617 of which 17,600 cached, 8 completion tokens)
plus 2 `mind.predict` that are Tier B on gx10-2. So **~92 % of the completions
were SEV**. A two-variable least squares of inference-seconds on (SEV describes,
gateway Tier A calls) over 13 intervals gives **3.181 s per describe**
(`reg.py`); subtracting a warm at 0.3–0.8 s gives **3.36–3.42 s**. Take
**3.2 s of engine inference per describe**, and note the client-side wall time is
larger: `sev_event.call_ms` p50 **3,579 ms**, mean 3,682 ms (n=1,299), the gap
being the upload of a **290 KB mean mp4** (max 601 KB) plus HTTP.

**SEV's prefill is essentially uncached.** `prompt_tokens_cached_total` moved
161,600 in a window whose 9–10 warms alone account for ~158,400 at 17,600 each;
the residual over 89 describes is ≤36 tokens of ~2,400. `sev_event.prompt_tokens`
takes exactly **three values** — 1,778 (n=2), **2,296 (n=1,145)**, 2,814 (n=152) —
one per clip frame count, ~259 tokens a frame. Every describe is a fresh
~2,400-token prefill.

**Scaled to the day (5,463 describes × 3.2 s):**

| | seconds | as a share of 21.669 h |
|---|---:|---:|
| all describes | 17,482 s = **4.86 h** | **22.4 %** |
| the 3,925 `filtered_non_event` | 12,560 s = **3.49 h** | **16.1 %** |
| all 4,163 filtered | 13,322 s = 3.70 h | 17.1 % |

**Correction to the brief's figure.** Results 100's "~25 minutes of Tier A time
in 68" used `sev_event.call_ms` (client wall time, 3.94 s median). On the
engine's own prefill+decode the same 380 non-events are **~20.3 minutes**. Both
are right about different clocks; the engine-held number is the smaller one.

### A.1.3 Completion length does NOT distinguish a non-event from an event

Over the whole population the engine reports **30.3 generation tokens per
request**; `sev_event` rows (events only) read mean **36.6**, p50 36, max 55. A
non-event reply is therefore roughly as long as an event reply — the model emits
the full DOING / EVENT / SIGNIFICANCE block either way. **A filtered describe
costs what an event describe costs.** There is no cheap-failure path.

### A.1.4 Ryan's turns that began while a describe was in flight — **NOT ZERO**

The brief's expectation ("results 54's hold and abort should make this zero") is
**wrong as written**, and two different questions are being asked in the same
units. Both are answered.

**(i) Turns whose VOICE ONSET fell inside a describe.** This is what the abort
exists to catch, so it cannot be zero — the abort *is* its count.
`sev_aborted`: **70 all-time** (first 2026-09-20T21:44:45Z), **13 in the epoch**.
66 of the 70 match a `reachy` `runs` PENDING beginning within 30 s
(`abortcost.py`); 4 do not — VAD opens that never became a turn. Regimes:
**68 `post_admission`, 2 `admission`, 0 `pre_send`**; `elapsed_since_send_ms` p50
1,915 ms, max 8,358. `onset_to_read_ms` p50 **119 ms**, p90 171, max 189 — the
50 ms watcher meets its budget. `sev_held` 73 all-time (71 at assemble,
2 pre-send).

**The abort costs the turn nothing measurable:**

| arm | n | TTFT p50 | p90 |
|---|---:|---:|---:|
| turns that caused a `sev_aborted` | 66 | **774 ms** | 4,402 |
| control: no abort or hold within 30 s | 125 | 1,337 ms | 3,472 |

delta **−562 ms**, Mann-Whitney p = 0.152. **Power line:** sd(control) = 3,288 ms,
MDE in means = **1,402 ms** at n = 66 vs 125 — so this arm could not have detected
results 75's +814 ms, and the honest verdict is *no cost seen, underpowered
below ~1.4 s*, not *no cost*. The point estimate is negative.

**(ii) Turns whose Tier A REQUEST began while a describe was still decoding.**
This is the one that costs TTFT, and it is **not zero and not covered by the
abort**. Population: `runs` `session_id='reachy'`, `writer='brain.turn'`, state
PENDING joined to its STREAMING row for `ttft_ms`; bench sessions excluded by
`session_id` before anything was counted (`reachy-iv`, `bench19-speak`,
`bench-56-*`, `ceiling-*` etc. are all out). Era = the SEV era,
2026-09-19T05:35:08Z (first `sev.described` on a tick row) → now, **384 turns
with a TTFT**.

#### THE DENOMINATOR, NAMED (corrected 2026-09-25 ~11:0xZ)

The figure below — *how often a turn's request lands inside a describe* — was
first written with **two** denominators: post-abort 8/279 here and 8/261 in
Part E's table, consistent with each other but different questions. Its
era-wide form carried a **third**, 457, which belongs to no window this file
names. All three are now one, because a figure quoted onward has to mean one
thing:

> **The denominator is the turns that reached a first token**: `runs`
> `state='PENDING'`, `writer='brain.turn'`, `session_id='reachy'`, joined to
> its `STREAMING` row with `ttft_ms IS NOT NULL`, from the era bound. **384**
> in the era, **261** since the abort shipped, **123** before it.

**Why that one.** The exposure figure never travels alone: every other column
it is quoted beside — the A and C TTFT medians, the +1,230 ms, the bootstrap
CI, the MDE, and the voice/presence split of Part E — is measured on the turns
that have a TTFT, and an exposure rate printed in the same row as a cost has
to be over the turns whose cost could be read. It answers *how often does it
happen where we could have measured what it cost.*

**The quantity this is NOT.** *How often does it happen at all*, over every
turn whose request began, is **8 of 279 = 2.9 %** since the abort (**25 of
403 = 6.2 %** in the era, **17 of 124 = 13.7 %** before it). That is a
different question and this file does not answer it with these numbers.
The two are not in tension: the 18 post-abort turns with no `STREAMING` row
(19 in the era) were re-tested against the same describe intervals and **0 of
them landed inside one**, so the numerator is the same 8 on both populations
and the 2.9 % differs from the 3.1 % only by a 6.9 % larger denominator
(`bench/106/gx10-1/denom.py`, read-only, 2026-09-25):

```sql
-- the denominator, both ways, post-abort; the numerator is the same 8
SELECT COUNT(*) FROM runs p                                 -- 279, "at all"
 WHERE p.state='PENDING' AND p.writer='brain.turn'
   AND p.session_id='reachy' AND p.ts>='2026-09-20T21:44:45';
SELECT COUNT(*) FROM runs p                                 -- 261, THE ONE
  JOIN runs s ON s.run_id=p.run_id AND s.state='STREAMING'
 WHERE p.state='PENDING' AND p.writer='brain.turn'
   AND p.session_id='reachy' AND p.ts>='2026-09-20T21:44:45'
   AND s.ttft_ms IS NOT NULL;
```

**And 457 was never either of them.** It is the PENDING count from
**`ts >= '2026-09-19'` — midnight**, 5 h 35 m before the era bound this
paragraph names; over the era itself the all-PENDING count is **403**. A
denominator taken over a window wider than its numerator's understates the
rate by construction, which is why the same 25 read 5.5 % here and 6.5 % in
Part E's table. CLAUDE.md's rule for it: *the window's start is read from the
record that made it true*.

**25 of 384 PENDINGs (6.5 %) fall inside a describe that was still running** —
and **all 25 are `event` describes, because a filtered describe leaves no row**.
The true figure is ~3.7× that: event describes occupy
1,300 × 3.68 s / 78,010 s = **6.1 %** of the epoch, which is what 6.5 % measures
(and the agreement of those two is the check on the method); all describes
occupy 5,463 × 3.2 s / 78,010 s = **22.4 %**, so the true exposure is about
6.5 % × 22.4/6.1 = **24 %**. **About one turn in four begins inside a describe,
and the ledger can see one in fifteen.**

**Since the abort shipped** (09-20T21:44:45Z) the visible exposure fell from
17/123 = 13.8 % to **8/261 = 3.1 %**, so the abort is working — but 8 is not 0,
and the eight have one shape (`gap.py`):

| turn PENDING | ttft_ms | describe started BEFORE pending | remaining at pending |
|---|---:|---:|---:|
| 2026-09-21T03:15:12.135Z | 8,820 | 2.91 s | 8.65 s |
| 2026-09-22T00:32:51.825Z | 2,740 | 0.50 s | 4.98 s |
| 2026-09-23T20:34:35.408Z | 948 | 2.38 s | 1.40 s |
| 2026-09-24T00:59:12.449Z | 2,578 | 1.08 s | 4.88 s |
| 2026-09-24T01:11:52.815Z | 2,474 | 0.50 s | 4.67 s |
| 2026-09-24T03:10:00.163Z | 1,936 | 1.54 s | 3.98 s |
| 2026-09-24T15:36:30.650Z | 1,840 | 2.83 s | 3.18 s |
| 2026-09-25T01:43:33.672Z | 1,779 | 1.63 s | 4.74 s |

**Every one of them started its describe 0.5–2.9 s BEFORE the turn's request.**
That is the hole, and it is named: SEV's two gates are `_onset_read` ("has he
begun to speak", `sev.py:2098` and `:2473`) and `_speech_busy`
("is a `runs` row PENDING or STREAMING", `gist.py:547`, reached at
`sev.py:2117`). **Between the end of his utterance and the brain writing the
PENDING row — STT finalisation, results 52 Part D stage 1 put the run 2,638 ms
p50 behind the first voiced frame — both gates read clear.** SEV launches into
that window and is still decoding when the turn's request arrives. It is not a
race the abort can win: the abort fires on onset, and by then the describe has
not started yet.

---

## A.2 — what the non-event describes cost that anyone notices

### The arm the brief specifies cannot be run

"TTFT on Ryan's first request when a describe finished inside the previous
second" has **n = 5** on the visible population (p50 1,127 ms against a clear arm
of 280 at 784 ms, +343 ms). **Power line, written before the values were read:**
sd(clear) = 4,159 ms, MDE in means = **5,258 ms** at n = 5 vs 280. Nothing is
testable there. The arm would be n ≈ 21–27 if every describe left a row
(a describe finishes every 14.3 s at 252/h, so P(one finished in the previous
second) ≈ 7 % of 384 turns). Widened to 2.0 s it is n = 12, p50 1,143.5 ms,
+360 ms — still under its MDE. **A.2 as written is unanswerable with today's
instrument, and that is B.2's argument in one line.**

### The arm that IS powered: a describe still in flight at the request

`a2.py`, `a2b.py`. Same population, same exclusions.

| arm | n | TTFT p50 | p90 | mean | uncached p50 |
|---|---:|---:|---:|---:|---:|
| A describe in flight at PENDING | **25** | **2,014 ms** | 4,818 | 2,545 | 534 |
| C no event describe within ±10 s | **280** | **784 ms** | 3,710 | 2,043 | 499 |

* median difference **+1,230 ms**, bootstrap 95 % CI **[+935, +1,770] ms**
  (20,000 resamples, seed 20260925), Mann-Whitney **z = 4.15, p = 3.35e-05**.
* **Confounder controlled.** TTFT on this engine is driven by uncached prefix
  tokens (n=95 at 1–400 → p50 585 ms; n=202 at 401–1,000 → 784; n=42 at >1,000 →
  1,295). Restricted to the dominant band **uncached 200–800**: A n=20 p50 1,975
  vs C n=217 p50 665, **+1,310 ms**, CI [+1,094, +1,870], p = 1.31e-05.
* **Mechanism, and its limit.** TTFT rises **663 ms per second of the describe's
  remaining time** at PENDING, Pearson r = 0.784. But remaining/total = 0.72, and
  against the describe's *total* duration the fit is r = 0.742, slope 515 ms/s.
  At n = 25 the two are collinear, so "contention with this describe" is
  supported but **not separated from a common-load confounder**. I am not
  claiming it is separated.
* Arm C is **contaminated**: it means "no *event* describe within ±10 s", and
  non-event describes are invisible, so roughly three quarters of the engine's
  describe time is inside the control. That biases the delta **toward zero**, so
  +1,230 ms is a floor.
* `request_queue_time_seconds` is **0.000 s** across the live window — the cost
  is not queueing behind the describe, it is sharing the batch with it.

**The comparison the brief asks for.** Results 75's +814 ms is clause-0 TTFB on
**gx10-2**, a gist contending with the TTS on that box. SEV's number is TTFT on
**gx10-1**, the brain's own reply. They are different boxes and different
stopwatches and should not be added; what is comparable is the shape and the
size: **SEV's in-flight cost (+1,230 ms p50, +1,310 band-matched) is larger than
the gist's (+814 ms p50) and lands on a ~4× more frequent event.**

---

## B.1 — why 76 % find nothing, and the levers

### The trigger chain, read (`perception/src/perception/sev.py`)

* `__call__`, `:1815`. Every tick: gray 160×90 (`:2016`), `_note_presence`
  (`:1886`), push. If armed, wait `postroll_s` 2.5 and `_assemble`. Else if
  `now - _last_fire_at < cooldown_s` **6.0** → `skipped_cooldown` (195,015 ticks
  in the epoch; ticks, not fires). Else score the newest `MOTION_WINDOW` **3**
  grays.
* **The motion path, `:1852`:** `gate.motion >= MOTION_THRESH 8.0` → fire. The
  source comment is explicit: *"THE MOTION PATH IS NOT GATED"* — presence lags an
  arrival (`persons.MINT_FRAMES` 8 hits in `MINT_WINDOW_S` 5 s) and an arrival is
  motion, so the first motion fire is what resumes the low-fire. **95.2 % of all
  fires.**
* **The low-fire, `:1864`:** due every `LOWMOTION_INTERVAL_S` 25.0 s since the
  last fire **or skip**; gated by `_lowfire_allowed` on `room_now.n_present`
  (task 47), **fails OPEN** (`lowfire_failopen` = **0** in the epoch, as results
  100 found). 269 fires, 1,028 skips.
* `_assemble`, `:2069`: `_speech_busy` (a live `runs` row) → `skipped_speech` 107;
  `_onset_read` → `held_assemble` 7; `_pending`/`_in_flight` → `skipped_inflight`
  13. Clip = preroll 2.0 + postroll 2.5 at `SAMPLE_HZ` 2.0 → 8 frames, ~4.0 s.
* `_do`, `:2440`: frame floor, cv2, ego-motion `EGOMOTION_PX` 50.0, mux; second
  `_onset_read` before the POST; `TierAClient.complete` (`:1428`, class at `:1340`) — a fresh
  stdlib `http.client.HTTPConnection` per call, `priority` 1, `max_tokens` 256,
  `temperature` 0.2, `enable_thinking` false, 25 s deadline.
* `c.described += 1` at `:2538`, **after the reply, before any filter**.
* `filter_event`, `:1067`: **`FILTER_NON_EVENT` is returned by TWO different
  conditions** — `if not event or not event.strip()` (the reply carried no
  `EVENT:` line at all) and `_NON_EVENT.match(text)` (the model said
  none / nothing / no change). Then `_CAMERA_TALK`, `_EGO_TALK`, the donning
  cross-check. A `filtered_non_event` describe **returns with no ledger row**.

### Why 76 % find nothing — three answers, one of them unanswerable

1. **The trigger's predicate and the filter's predicate are different
   questions.** The trigger asks "did the mean gradient residual over three
   160×90 grays clear 8.0" — a hand, a shift in a chair, a screen. The filter
   asks "did the VLM name a new, non-camera, non-ego event". Ordinary continuous
   activity clears the first and fails the second. 95 % of fires are motion
   fires.
2. **It is not a busy-regime artefact.** The non-event fraction is flat at
   65–80 % across every describe rate (table in A.1.1) and across every day
   since 09-19. Any lever that only throttles the rate removes events and
   non-events in the same proportion.
3. **Which of the two `FILTER_NON_EVENT` conditions fires is UNKNOWABLE today,
   and it decides the fix.** `form` is `lines` on **6,240 of 6,240** `sev_event`
   rows all-time — the `loose` and `prose` rungs of `parse_reply` have **never**
   produced an event, by construction (a prose reply leaves `event=None`). So a
   reply that drifted out of the asked-for shape is counted as
   `filtered_non_event` and is indistinguishable, in the record, from the model
   saying "nothing changed". If the 76 % is mostly shape drift the fix is the
   prompt; if it is mostly "nothing changed" the fix is the trigger. **One
   counter holds both and nobody can tell them apart.** This is the strongest
   single argument for B.2.

### The replay table (`replay.py`, `replay2.py`)

Population: the epoch's **5,463 describes** (per-minute `tick_summary` deltas,
full population) and its **1,299 `sev_event` rows** (exact times, the only
describes whose outcome is on record). Misses are counted against the real
events; a lever's saving is its declined describes.

| lever | kept | declined | saving | events kept | **MISSED** | miss % | emitted missed |
|---|---:|---:|---:|---:|---:|---:|---:|
| L1 roster changed this or previous minute | 4,489 | 974 | 17.8 % | 1,174 | **125** | 9.6 % | 74 |
| L2 roster changed this minute | 4,199 | 1,264 | 23.1 % | 1,131 | **168** | 12.9 % | 104 |
| L3′ **presence gate on the motion path** | 5,205 | **258** | **4.7 %** | 1,299 | **0** | **0.0 %** | **0** |
| L4 gist cadence, ≤1 describe / 60 s | 903 | 4,560 | 83.5 % | 413 | **886** | 68.2 % | 747 |
| L5 cooldown 6 → 10 s | 4,385 | 1,078 | 19.7 % | 994 | **305** | 23.5 % | 260 |
| L5 cooldown 6 → 15 s | 3,255 | 2,208 | 40.4 % | 853 | **446** | 34.3 % | 388 |
| L5 cooldown 6 → 25 s | 1,771 | 3,692 | 67.6 % | 683 | **616** | 47.4 % | 525 |
| L6 frame-diff threshold | — | — | **UNKNOWABLE** | see below | see below | | |

Method notes, because they bound what the table means:

* **L1/L2** (roster = any `perception.objects` `object.enter`/`object.leave` row,
  6,239 in the epoch) and **L3′** are evaluated at **one-minute** resolution for
  the saving (the describe count is only known per minute) and at **exact event
  time** for the misses. Sub-minute alignment is the only approximation.
* **L4/L5** are cadence levers. Their saving is exact (a per-minute cap). Their
  misses are replayed **on the event timeline** under the most generous possible
  assumption — every kept slot is spent on a describe that would have found an
  event — so the miss counts are **LOWER BOUNDS**. The true misses are larger.
* **L3′** is presence reconstructed from the room's own
  `person.enter`/`person.reappear`/`person.leave` rows as a key set, starting
  from a known-empty state (the 08:24:30Z perception restart rebuilds the room —
  `tick_started` shows the gallery and persons reloaded). **It is only sound on
  this epoch**: over longer spans a stale `anon:`/`tr:` key never leaves and the
  set never returns to empty (7 episodes in six days). The per-calendar-day runs
  in `replay2.py` are **unsound for that reason and are not reported here.**

**L6, the frame-diff threshold, has no replay and cannot have one today, and the
reason is itself a finding.** The gate compares `score_sequence(buffer.window(3))`
against 8.0. **That number is written nowhere.** The only motion on the record is
`sev_event.motion`, the *clip* score — `score_sequence` over ~8 grays spanning
4.0 s, a mean over 7 pairs — a different quantity on a different window. Its
distribution over the day's events is **min 2.1, p10 4.0, p25 5.3, p50 7.1,
p90 13.1, max 33.8**: **58 % of the day's real events have a clip motion BELOW
the gate's own threshold of 8.0**, because averaging a 0.2 s movement over 4 s
divides it down. A lever tuned on that column would delete 754 events (575
emitted) at the threshold the gate already uses. And the saving is unknowable in
either column, because **a filtered describe leaves no row and therefore no
motion number**. Per the brief's own rule, L6 is **not a candidate**.

### Verdict on Part B.1

**No cheap pre-filter available today declines the non-events.** The only lever
in the table with **zero misses** — presence-gating the motion path — saves
**4.7 %**, because the room is occupied 67 % of the epoch. Every lever that saves
materially deletes real events at 10–68 %, and the trade is worst where the
saving is best. The 76 % is a property of **what the model answers**, not of any
signal available before the call, and it cannot be improved by a trigger change
without measuring which of the two `FILTER_NON_EVENT` conditions is firing —
which needs B.2.

L3′ is still worth having for a different reason: in the 7-hour empty stretch it
declines **100 % of the describes for 0 events**, 258 calls = ~14 minutes of
engine inference, and it is the honest fix for "motion in an empty room". Its
real cost is not in this table: presence LAGS an arrival by up to `MINT_WINDOW_S`
5 s, and the arrival is exactly the event SEV most wants. Measured:
**0 of 6,212 events since 09-19 land in the 30 s before a presence episode's
first person row** — but with only 7 reconstructable episodes that is an
underpowered null, not a clearance, and any implementation needs the
"first motion fire resumes the low-fire" comment at `sev.py:1853-1862` honoured.

---

## B.2 — the visibility fix: **the row, not the gateway**

### What is actually broken, measured over the day (`gwday.py`)

| | |
|---|---:|
| SEV describes on this engine | **5,463** |
| gateway Tier A rows (`model_gateway`, `tier='a'`) | **840** (warm 636, appraiser 119, turn 75, history_summary 4, six one-offs) |
| total Tier A calls on this engine | **6,303** |
| **SEV's share** | **86.7 %** |
| `perception.sev` rows written | 1,320 (1,300 `sev_event` + 13 `sev_aborted` + 7 `sev_held`) |
| **ledger under-reports SEV's engine calls** | **4.14×** |
| **ledger under-reports TOTAL Tier A calls on this engine** | **7.50×** |

**Two corrections to the brief, both from measuring a day instead of 68 minutes:**

* **"95 % of ambient Tier A is SEV" is a busy-window figure; the day's is
  86.7 %.** Results 100's window had `warm` at 2 calls because Ryan was silent
  and `PeriodicWarm` holds with `HELD_NO_VOICE`; over a full day the warm fires
  636 times. 95 % is right for that window and overstates the day.
* **4.7× → 4.14×** on the same definition over a full day. Same order, and the
  number worth quoting is the third one: **anyone reading the gateway ledger for
  "how many Tier A calls did this engine serve" is off by 7.5×.**

### The recommendation: **SEV writes a `perception.sev` row per describe**

Not the gateway route. Six costs, priced.

**The row route — cost.**

1. **Volume.** 5,463 rows/day against 1,320 today: **+4,143 rows/day**. Modelled
   on `perception.gist`'s `gist_call` row, which is **439 bytes mean** and already
   carries exactly the wanted fields and **`chars` and never the sentence**
   (`event ok tier ts started_at call_ms encode_ms jpeg_bytes frame etag
   prompt_tokens completion_tokens finish_reason chars error every_s aborted
   reason abort at`). That is **+1.82 MB/day** against a ledger already writing
   18–25 MB/day — **+8 %**. A full `sev_event` row is 1,352 bytes; the call row
   must be the small one, not a copy of the event row.
2. **Two instruments.** The complaint in the brief is right: a reader would have
   `sev_call` (every call) beside `sev_event` (the ones that produced
   something), and the second is a subset of the first. Mitigation is the one
   `gist_call` already uses — the call row carries the **result class** and the
   event row carries the event; a reader joins on the id, and `described` on the
   tick row stays the count of record.
3. **Write path.** `_queue_row` → `StoreSocketLedger`, one socket, no lock,
   strict request/reply. 4,143 more rows/day is 0.05/s; `rows_lost` is 0 today
   with `ROWS_MAX` capping the deque. Not a risk, but the deque bound is the
   thing to re-read.

**The fields the row must carry**, and the reason each is not optional:

* `result_class` ∈ {`event`, `non_event_empty`, `non_event_said_none`,
  `camera_narration`, `ego_narration`, `static_onset`} — **the split of
  `FILTER_NON_EVENT` into its two real conditions is the single most valuable
  field**, because it is the one that says whether the fix is the prompt or the
  trigger, and today it does not exist in any form.
* `form` (`lines`/`loose`/`prose`/`none`) and `raw_chars` — **chars, never the
  text**. `parse_reply` already computes both; they are dropped on every
  filtered describe.
* `started_at`, `call_ms`, `prompt_tokens`, `completion_tokens`,
  `finish_reason` — without `started_at` + `call_ms` on every call there is **no
  in-flight interval for 76 % of describes**, which is precisely why A.1.4 and
  A.2 above are lower bounds and why A.2's specified arm has n = 5.
* `trigger`, `gate_motion` (the number the gate actually compared, which is
  written nowhere today — see L6), `clip.frames`, `clip.bytes`.

**The gateway route — cost, and why it loses.**

1. **There is no route.** "The gateway is a module inside the brain process"
   (`REWRITE-PLAN.md` 6.2, `brain/app.py:42`). Perception is a separate process;
   SEV would need a **new brain HTTP endpoint** carrying a **290 KB mean
   (601 KB max) mp4**, base64'd to ~390 KB, at up to **10/min**, through the
   asyncio loop that serves Ryan's voice. That is a new failure surface on the
   turn path to gain a ledger row.
2. **It couples the robot's eyes to the brain's restarts.** Measured tonight:
   SEV described 8 and 6 times in the minutes spanning the 05:59:37Z brain
   restart. Through the gateway those describes are lost, and the perception
   fault surface (`_check_silence`, `SILENT_AFTER_S` 75 s) would fire on every
   brain restart.
3. **The double-encoding trap, confirmed live**: 1,200 of 1,200 `model_gateway`
   rows in the epoch are `json_type='text'`, so every future reader of SEV's rows
   inherits the `json.loads`-twice requirement that has already cost this project
   three briefs.
4. **The abort seam would be rebuilt.** Task 54 B.3's socket shutdown is measured
   and works (`onset_to_read_ms` p50 119 ms, 66/70 aborts matched to a turn, no
   measurable TTFT cost). The gateway has its own ambient abort
   (`AmbientAborted`, `gateway.py:320`, "Tier A at priority ≥ 1"), which is
   arguably better-placed — but swapping a proven seam for an unproven one is a
   second project, not a visibility fix.
5. **The one thing the gateway route would genuinely add** — SEV inheriting the
   brain's ambient hold, so a describe cannot start during the STT-final gap
   found in A.1.4(ii) — **is obtainable without it**: SEV's `_speech_busy`
   already reads `runs`, and the gap is that no row exists yet. The cheap fix is
   a gateway-published "a turn is being transcribed" state, or extending
   `voice.speaking`'s window across STT finalisation. **That is a Part C-shaped
   question and is not implemented here.**

**Recommendation: the row.** It is 1.8 MB/day, it reuses a shape already in the
repo, it keeps perception independent of the brain, and it is the only one of the
two that answers the question that actually blocks Part B — which of the two
`FILTER_NON_EVENT` conditions is firing.

---

## C.1 — the knob to pause SEV: **it exists, and it is not a pause**

**`PERCEPTION_SEV`.** `perception/src/perception/tick.py:992` (`SEV_ENV`), read
at `:1257` as `_env_on(SEV_ENV)` with `default=True` (`:1005-1009`: absent or
empty → the default). `PERCEPTION_SEV=0` makes `build_tick` skip the stage
entirely and record `{"attached": false, "why": "PERCEPTION_SEV=off"}` (`:1256`),
exactly as `PERCEPTION_FRAME_SNAPSHOT=off` renders today.

**Its live state, read from the running process and not from a brief:**

* `/proc/78468/environ`, **five named variables only**: `PERCEPTION_SEV`,
  `PERCEPTION_SEV_ONSET`, `PERCEPTION_SEV_LOWFIRE_PRESENCE`, `PERCEPTION_GIST`,
  `PERCEPTION_OBJECTS` — **all `<ABSENT>`**, so all at their defaults.
* `grep -c '^PERCEPTION_SEV=' /home/ryan/.config/hexapod/perception.env` → **0**
  (the unit's `EnvironmentFiles=`). The file sets `PERCEPTION_SEV_URL` and
  `PERCEPTION_SEV_MODEL` and nothing else of SEV's.
* The live `tick_started` row (2026-09-24T08:24:33.070Z) reads
  `"sev":{"attached":true,…}` with `stages` = pose, detect, identify, assign,
  update, objects, gist, **sev**, room, gaze, faces_feed; trigger
  `motion_thresh 8.0, lowmotion_interval_s 25.0, cooldown_s 6.0, window 3,
  gray [160,90]`; client `http://127.0.0.1:18300`, `priority 1`,
  `max_tokens 256`, `keyed false`, `abortable true`.

**Why it is not the knob a bench wants.** It is read **once, at process start**.
Using it costs a **perception restart**, and the restart is not free:

1. **It resets every SEV counter**, which is the instrument the bench window is
   measured with (the reset table at the top of this file is the evidence — a
   reset is visible as `described` going backwards). A bench that pauses SEV by
   restarting perception destroys its own before-figure.
2. **It rebuilds the room**: the `tick_started` row shows the gallery reloaded
   (1 person, 12 vectors, 500 person rows), persons rehydrated (6 persons, 29
   prototypes, 18 retired banks skipped), identity re-seeded. The arrival-wake
   bookkeeping (task 35) runs again.
3. **It blinds the robot** for the restart, and the way back is a second restart.

**`PERCEPTION_STAGES`** is the only other stage switch and it takes `full` or
`ingest` only (`tick.py:1095-1099`) — far too blunt.

**So: the knob exists; a runtime pause does not.** What would be added — **and
is not added here** — is a start-time-free pause: a `state` row or a knob the
tick re-reads each tick (perception does not read the brain's `knobs` table
today; `knobs` is brain-side only, 15 rows, all `gate.*`/`turn.*`/`robot.*`/
`tts.*`), behind a **default of on**, checked in `SevStage.__call__` before the
gate, so a bench arm can hold SEV for its window and release it without a
restart and without resetting a counter.

**And the second half of the brief's reason, which the data supports:** a quiet
engine is not readable from the four-clause gate — but it **is** readable, right
now, with no code change, from two places the bench can query directly:

* **`vllm:num_requests_running` on `127.0.0.1:18300/metrics`** — a gauge that
  answers "is this engine busy" at the instant of the read. In the live window it
  read 1.0 on 4 of 10 samples against a measured 40.0 % busy fraction. This is
  the honest fifth clause: it reads the engine, not a proxy for it.
* **The two `tick_summary` rows bracketing the bench window** give the exact
  describe count during it, reset-aware — which is how every number in this file
  was derived, and it converts any bench arm into a SEV-exposure-labelled arm
  after the fact.

A presence predicate from `room_now` is **not** sufficient on its own: presence
was true for 67 % of the epoch and the L3′ replay declines only 4.7 % of
describes. Presence tells you when SEV is quiet on an empty room; it does not
tell you the engine is quiet.

---

## What in the brief the data contradicts

1. **"how many of Ryan's turns began while a describe was in flight … should be
   zero."** It is not zero and it cannot be. The abort is the *response* to that
   event, so its count (70 all-time, 13 in the epoch) *is* the count. The
   separate, costly question — turns whose *request* began inside a describe — is
   **25 of 384 visible (6.5 %), ~1 in 4 in truth**, and **8 of 261 since the
   abort shipped**, all of them describes that started **0.5–2.9 s before** the
   request in the STT-finalisation gap that neither gate covers. The denominator
   is the turns that reached a first token, named and defended in A.2; *how
   often it happens at all* is 8 of 279 and is a different question.
2. **"95 % of this box's ambient Tier A traffic is SEV."** 95 % is the 68-minute
   window's figure, taken while `PeriodicWarm` was held for want of a voice
   session. Over a full day it is **86.7 %** (5,463 of 6,303).
3. **"the gateway ledger under-reports its engine calls 4.7×."** Over a full day,
   **4.14×** on SEV's own calls, and **7.50×** on the engine's total Tier A call
   count — the second number is the one a ledger reader is actually wrong about.
4. **"~25 minutes of Tier A time in 68."** That is client wall time. On the
   engine's own prefill+decode the same calls are **~20.3 minutes**. Both are
   defensible; they are different clocks and should be labelled.
5. **"it reads ~0.5/min idle."** The idle mean is 0.60/min, but it is itself a
   mean over a bimodal idle: **83 % of empty-room minutes are exactly 0**, with
   bursts to 7/min. Five consecutive hours (09:00–14:00Z) had **zero** describes.
   Under occupancy it is 6.00/min with 79 minutes at exactly **10/min**, the
   `COOLDOWN_S` ceiling, which is reached and not merely approached.
6. **"a frame-diff threshold"** as a candidate lever: the gate's own motion number
   is recorded nowhere, and the only motion column that exists (`sev_event.motion`,
   the clip score over 4 s) sits **below the gate's threshold of 8.0 on 58 % of
   the day's real events**. The two are not the same quantity and must not be
   used for each other.

## Smaller things noticed, not acted on

* `SevCounters.call_ms` is a plain `list[float]` appended once per describe and
  never read or trimmed (`sev.py:1638`, appended at `:2528` (`call_ms = (time.perf_counter() - t0) * 1000.0` then `c.call_ms.append`)). ~5,500 floats after
  21.7 h — trivial today, unbounded by construction, and the only unbounded
  series in a dataclass whose every other series is a `deque(maxlen=…)`.
* `filtered` (237) and `filtered_non_event` (3,925) are siblings that do not sum
  the way a reader expects: `filtered` counts only the non-`non_event` filters
  (`sev.py:2554`), so `described = events + filtered + filtered_non_event`.
  Worth a line wherever these are read.
* `sev_dropped` rows stop at 2026-09-24T04:34:51Z (2,269 all-time, 2 since
  09-24). Not investigated; `clips_dropped` is 13 in the epoch, so the drop paths
  are simply idle — but a reader querying `sev_dropped` for a recent window gets
  a zero that means "nothing dropped", not "nothing recorded".

---

# Part E — the ambient hold: DESIGN ONLY

Written 2026-09-25 06:4xZ (`date -u`, gx10-1). **Nothing was built.** No source file
changed, nothing restarted or signalled, no commit, no `git add`. Store opened
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`, `uri=True`, columns
selected by name; `turns.text` was never selected and no `sev_event.text` or
`json` column was printed. The live `/run/user/1000/hexapod/speech-onset.json`
was read once (201 bytes, `busy:false`, `reason:"writer_start"`, `pid 2904876`).
Scripts: `…/scratchpad/106/e1.py … e10.py`.

**Corrected 2026-09-25 ~11:2xZ (records task).** That path is wrong: the ten were
written to the scratchpad ROOT, never under `scratchpad/106/`. All ten are now in
the repo at `bench/106/gx10-1/e1.py … e10.py`, and `README.md` there says what each
of the six this file never names individually produced.

## E.0 — the brief's premise is refuted, by the source and by the rows

Part E was briefed as *"SEV fires into the STT-finalisation gap: `_onset_read`
says he has stopped speaking and `_speech_busy` says no run exists yet."*
**Both halves are wrong, and the second one is wrong in a way that changes the
whole design.**

### E.0.1 The onset state does not clear at the end of an utterance

`brain/src/brain/speech_onset.py` sets busy at the **first voiced frame**
(`OnsetWriter.note_onset`, `:272-296`, called from
`gateway_voice/session.py:2941-2949`, wired at `:477`) and clears it at exactly
three places, none of which is the end of speech:

* the **bound run's terminal** row — `note_run_state`, `:336-342`, tapped from
  `turn/engine.py:4866`;
* the bound run's **STREAMING** row, only under `BRAIN_SPEECH_ONSET_END=first_delta`
  (`:343-353`); the default is `END_FINAL` (`:167`, `:215`);
* the **ceiling**, `_expire_locked`, `:426-435`, deadline `open_wall + 30.0 s`
  (`CEILING_S`, `:133`), enforced on the read side at
  `perception/src/perception/speech_onset.py:282-283`.

`note_onset` sets `_run_id = None` (`:290`), so a previous run's terminal cannot
clear a fresh onset. **The busy window therefore spans the STT-finalisation gap
by construction.** There is no gap of the kind the brief names.

### E.0.2 All eight remaining cases are not Ryan's turns at all

The eight rows of A.1.4(ii) were looked up by their PENDING timestamps:

```sql
SELECT id, ts, run_id, session_id, gate, admission_priority
  FROM runs WHERE state='PENDING' AND writer='brain.turn' AND ts LIKE ?||'%';
-- and, per run_id:
SELECT role, source, ts FROM turns WHERE run_id=? ORDER BY id;   -- no text column
```

**All eight read `gate='gates:not-voice'`, `admission_priority=30`, and their
user `turns` row has `source IS NULL`.** They are **presence wakes** — the robot
speaking first because somebody arrived. Their ledger rows carry
`turn_admitted` with `trigger='presence'` (67 of the 70 such runs in the era;
one is `iv_proposal_deliver`) and a `wake_delivered` row from
`brain.mind_loop`. Ryan had not spoken. No STT finalisation was in progress.
Seven of the eight fire within **1.8–10.9 s of a `person.enter`/`person.reappear`
row**; the eighth at 43.4 s.

### E.0.3 The population was pooled across two admission classes

A.1.4(ii) and A.2 take `runs` `writer='brain.turn'`, `session_id='reachy'`, and
stop there. That pools two populations that a column separates:

```sql
SELECT p.gate, p.admission_priority, COUNT(*)
  FROM runs p JOIN runs s ON s.run_id=p.run_id AND s.state='STREAMING'
 WHERE p.state='PENDING' AND p.writer='brain.turn' AND p.session_id='reachy'
   AND p.ts>='2026-09-19T05:35:08Z' AND s.ttft_ms IS NOT NULL
 GROUP BY 1,2;
```

**320 turns at `admission_priority=100`** — every one of them
`turns.source='voice'` (333 user rows) — and **64 at `gates:not-voice`**
(63 at priority 30, 1 at 15). Re-running A.2's own arms inside each class
(`e3.py`, `e7.py`; identical describe-interval construction, which reproduces
the file's 25 / 8 / 2,014 / 784 / 280 exactly):

| arm | n | in flight at PENDING | post-abort exposure | A p50 | C p50 | median Δ | MWU z |
|---|---:|---:|---:|---:|---:|---:|---:|
| **pooled (what A.2 reports)** | 384 | 25 (6.5 %) | **8 / 261 = 3.1 %** | 2,014 | 784 (n=280) | **+1,230** | 4.15 |
| **voice, priority 100** | 320 | 12 (3.8 %) | **0 / 217 = 0.0 %** | 1,928 | 690 (n=245) | **+1,238** | 2.79 |
| **presence wakes, `gates:not-voice`** | 64 | 13 (20.3 %) | **8 / 44 = 18.2 %** | 2,456 | 2,118 (n=35) | **+338** | **0.13** |

Every denominator in this table is **the turns that reached a first token**,
which is the definition A.2 names and the one this file uses everywhere; 217 +
44 = 261 and 320 + 64 = 384. (A.2 originally reported the post-abort row as
8/279, the *all-PENDINGs* denominator — a different question, resolved there.)

All twelve voice-turn collisions are **before** the abort shipped
(2026-09-20T21:44:45Z). **Since the abort shipped, the visible exposure of
Ryan's voice turns is zero — 0 of 217.** The abort did not "mostly" close the
hole it was built for; it closed it.

The presence-wake arm's delta is **+338 ms, bootstrap 95 % CI
[−15,097, +7,124] ms (20,000 resamples, seed 20260925), z = 0.13**, against
sd(control) 3,850 ms and an **MDE in means of 3,501 ms** at n=13 vs 35. **It is
consistent with zero and it could not have detected +1,230 ms.**

So: the +1,230 ms headline is a **voice-turn** number measured on a window that
is already closed, and the turns this Part E hold would protect are the ones
where no cost has been demonstrated. That does not make the hold worthless — see
E.6 and E.8 — but **nothing in this design may be sold on +1,230 ms.**

### E.0.4 The real mechanism is a common cause, not a race

A person walks in. That arrival is **motion**, and SEV's motion path is
deliberately **not gated** (`sev.py:1852-1862`: "presence LAGS a person walking
in … the first motion fire when somebody returns is what resumes the low-fire"),
so the arrival fires a describe within one tick. The same arrival makes
`persons` mint a wake, `RoomStage._drain_wakes` (`room.py:1216-1223`) writes a
`wake` ledger row, the brain's presence consumer picks it up and submits the
greeting. **The describe and the turn have the same trigger.** That is why the
presence-wake class is enriched **3.3×** over the base rate — 20.3 % exposure
against event describes occupying 6.1 % of the epoch (A.2) — while the voice
class sits at 3.8 %, below it.

It is also why A.2's "contention is supported but not separated from common
load" caution is understated for this class: for a presence wake, describe and
turn are **causally linked**, so a regression of TTFT on the describe's
remaining time is confounded by the arrival itself.

---

## E.1 — the hold, in one sentence

> **When perception's own room stage writes the `wake` row that will become the
> robot's next turn, SEV stops describing until that turn's request has gone out
> or a 12-second deadline passes — whichever comes first, and the deadline comes
> first if anything at all goes wrong.**

It is not an ambient hold on a transcription gap. It is a hold on a turn
**perception itself asked for**, for the few seconds the brain takes to answer.

---

## E.2 — the state SEV reads, and the transport

**There is no transport, and that is the design.**

The fact "a turn is about to be issued" is **minted inside the perception
process**, on the tick thread, at `RoomStage._drain_wakes`
(`room.py:1216-1223`). `RoomStage` already holds the `SevStage` object —
`self.sev = sev` at **`room.py:544`**, constructed that way at
**`tick.py:1296-1297`** (`RoomStage(persons, …, sev=sev)`), and already used for
`_sev_fold` at `room.py:708-723`. The hold is a method call on an attribute that
exists today. Nothing is serialised, nothing is polled, nothing crosses a
process boundary, and the brain is never asked.

**Measured lead.** For the 69 presence-wake runs whose `wake_delivered` row can
be joined back to the `wake` row it consumed:

```sql
-- per not-voice run: its wake_delivered row -> its wake_id -> that row's ts
SELECT ts FROM ledger WHERE id = <wake_id>;   -- against the run's PENDING ts
```

| interval | p10 | p50 | p90 | max |
|---|---:|---:|---:|---:|
| `wake` row written → turn's PENDING | 0.99 s | **5.81 s** | 9.78 s | 64.75 s |
| `wake_delivered` → PENDING | 0.000 s | **0.000 s** | 0.001 s | — |

The brain has **no lead at all** — it submits in the same instant it decides
(`presence.py:456-469` builds the `Turn`, `record` at `:472-504` writes the
row). **The entire 5.8 s of warning exists only in perception.** Any design that
waits for the brain to publish a state has thrown the lead away before it
starts.

### Why not the channel that already exists

The obvious alternative is to extend `brain/speech_onset.py` to publish busy for
any admitted turn, not just a voice onset, and let perception's existing
`OnsetReader` (`perception/speech_onset.py:212-252`) and abort watcher
(`sev.py:2259-2309`) do the rest. It is a good channel — atomic `os.replace`,
a read-side deadline, an explicit fail-open rule, counters, and a proven abort
seam. **It still loses, for one reason: `wake_delivered → PENDING` is 0.000 s.**
The brain would set busy at the same instant the request leaves, which is
exactly when A.1.4(ii)'s eight describes were already 0.5–2.9 s old. It would
buy the abort and not the hold.

It is worth having **as the second half** (E.3.4), not as the mechanism.

### Failure modes, named

Because there is no transport, the failure modes are not lost messages. They are:

1. **Mis-prediction.** Perception holds for a turn the brain **declines**.
   Measured: of 77 `wake` rows since 2026-09-19, **72 were submitted and 5 were
   declined** (`wake_delivered` `spoke=0`, `why` = "stale by 46 s / 85 s / 86 s /
   267 s"). That is **6.5 %**, and the declines arrive up to **267 s** late, far
   past any deadline. **Perception never learns.** This is the whole reason
   E.5's deadline is load-bearing rather than a backstop.
2. **The wake row never lands.** `LedgerWakeSink.deliver` (`room.py:441-458`)
   appends inside a `try` whose `except` **swallows** (`room.py:456-457`) and
   then returns `False` unconditionally (`:458`) — `False` here means "not
   delivered to a live consumer", **not** "the row was not written". An
   implementer who sets the hold on `deliver()`'s return value gets it backwards
   on every wake. **The hold must be set only on the append's success path**,
   which means `deliver` needs a new signal; reusing the return value is the
   trap.
3. **`RoomStage.sev is None`** (the stage not attached, `PERCEPTION_SEV=0`).
   No-op, exactly as `_sev_fold` is (`room.py:708-712`).
4. **A wake minted by something other than the room stage.** One of the 70 runs
   in the era is `iv_proposal_deliver` — an inner-voice proposal with no
   perception wake row. **It gets no hold**, and this design does not try to give
   it one.

**Perception does not read the brain's `knobs` table today** (C.1 of this file:
`knobs` is brain-side only, 15 rows, all `gate.*`/`turn.*`/`robot.*`/`tts.*`) and
**this design does not make it start.**

---

## E.3 — where it is set and where it is cleared, at file:line

Every line below was read at 2026-09-25 06:3xZ, not recalled.

### E.3.1 The state

Two fields on `SevStage`, beside the existing `_armed` / `_last_fire_at`
(`sev.py:1777-1811` is the constructor's neighbourhood; `SevCounters` is the
dataclass at `sev.py:1597-1638`):

* `_wake_hold_until: float | None` — wall deadline, `None` when not held;
* `_wake_hold_first_at: float | None` — when the **first** unexpired hold in
  this chain was set, for the chain cap of E.5.

Counters, on `SevCounters`: `wake_holds`, `skipped_wake_hold`,
`wake_hold_expired`, `wake_hold_chain_capped`, `wake_aborts`. They reach
`describe()` beside `held_assemble` at `sev.py:2861-2863`.

### E.3.2 SET — exactly one place

**`perception/src/perception/room.py:1216-1223`**, `RoomStage._drain_wakes`, on
the tick thread, immediately after the wake row has been appended successfully
(the append is `room.py:452-455`; see E.2 failure mode 2 for why the success
signal must be new). Guarded by `if self.sev is not None`. It calls
`self.sev.note_wake(at=wall)`, which takes `SevStage._lock` (`sev.py:1785`), sets `_wake_hold_until` and, if no chain is running,
`_wake_hold_first_at`, and increments `wake_holds`.

There is no second setter. A single setter is what makes E.4 enumerable.

### E.3.3 CLEAR and READ — on the tick, unconditionally

**`perception/src/perception/sev.py:1815`**, `SevStage.__call__`. The hold is
evaluated **after** `self._check_silence(now)` (`:1820`) and the frame/buffer
work, and **before** the cooldown check at **`sev.py:1850`** and the motion
branch at **`sev.py:1852`**:

```
if self._wake_hold_until is not None:
    if now >= self._wake_hold_until:        # THE ONLY UNCONDITIONAL CLEAR
        self._wake_hold_until = None
        self._wake_hold_first_at = None
        c.wake_hold_expired += 1
    else:
        c.skipped_wake_hold += 1
        return                              # after the buffer push, so the
                                            # preroll survives the hold
```

**The placement is the whole safety argument.** The clear sits on a path that
runs **every tick at 15 Hz whatever else is true**, so it cannot be starved by
the hold it clears. Putting the check inside `_assemble` (`sev.py:2069`) instead
would deadlock: `_assemble` also owns the `_speech_busy` probe (`sev.py:2087`,
`gist.py:547`), so a hold that blocks `_assemble` blocks the only reader that
could ever release it. **A hold whose clear is downstream of the hold is a hold
that never clears.**

The `return` is taken **after** `self.buffer.push_gray` / `push_jpeg`
(`sev.py:1836`, `:1838`), so the 2.0 s preroll keeps filling and the first describe
after the hold is not short a clip.

### E.3.4 ABORT — the describe already running when the wake lands

**`perception/src/perception/sev.py:2284`**, inside `_watch`, beside
`if state.busy:` — the predicate becomes "the onset says busy **or** a wake hold
is set". The abort itself is unchanged: `self.client.abort()` under
`_flight_lock` at **`sev.py:2304`**, the identity re-check at `:2303`, the
`_aborted` row at **`sev.py:2205`**. The watcher already polls at
`ONSET_WATCH_S = 0.05` (`sev.py:467`) for exactly as long as a describe is in
flight, and reads nothing while SEV is idle.

The abort row must say **which** channel fired it — the existing regime field on
`_aborted` takes a new value (`wake`) so `sev_aborted` rows stay separable from
the 70 voice aborts already on the record.

### E.3.5 What is NOT touched

`_speech_busy` (`sev.py:2117` → `gist.py:547`), `_onset_read` (`sev.py:2131`),
both onset read points (`sev.py:2098` at assemble, `sev.py:2473` before the
POST), `OnsetReader`, `OnsetWriter`, the brain. **No brain change is required
for E.1 to work.** If a brain-side half is wanted later, it is the one in E.2's
"why not" — and it is a separate landing with its own results.

---

## E.4 — the cost of a hold left set, and every path that must clear it

**A hold that is set and never cleared blinds the robot silently.** SEV stops
describing, `described` stops advancing, the Happening block empties, and
nothing says why. This file's own C.1 records what that looks like from the
outside, and `sev-detector.md` 15.9 records the precedent: the ego guard
"dropped every head-tracking clip, the feed went silent and nothing alerted — it
was found by a human noticing the Happening block was empty."

`SILENT_AFTER_S = 3.0 * LOWMOTION_INTERVAL_S = **75 s**` (`sev.py:375`) is the
fault surface. A hold longer than 75 s **manufactures the very fault the silence
detector exists to find**, and `_check_silence` (`sev.py:2313`) would report a
dead producer that is merely gagged. **Any deadline in this design must be well
under 75 s.** That is a hard ceiling read off the source, not a preference.

### The enumeration

| # | path | how it ends | clears by |
|---|---|---|---|
| 1 | **Normal**: wake row → brain submits → PENDING → run terminal | the run happens | **deadline** (E.5). The hold is not tied to the run's life; it ends when the request is out. |
| 2 | **Declined admission**: the brain reads the wake and says no | `wake_delivered` `spoke=0`. **Measured: 5 of 77 wake rows, "stale by 46–267 s"** | **deadline only.** Perception is never told. This is the single most likely abnormal path and it is 6.5 % of wakes. |
| 3 | **Cancelled run**: admitted, then barged or cut | `speech_outcome` `cancelled` (6 of 70), `cut` (1), `silent` (2) | **deadline.** The hold has usually already expired; nothing is owed. |
| 4 | **Brain never running / brain restart with the hold set** | no consumer at all | **deadline.** The hold is perception-local, so a brain restart cannot strand it and cannot clear it either. Measured tonight: SEV described 8 and 6 times across the 05:59:37Z brain restart — perception does not notice brain restarts, in either direction. |
| 5 | **The wake row was never written** (append raised, `room.py:456-457` swallowed) | nothing downstream | **the hold is never set** — see E.2 failure mode 2. This is why the setter sits on the append's success path. |
| 6 | **Exception on the tick between set and clear** | `SevStage.__call__` raises | the stage swallows per-tick by design; the two floats survive and the **deadline** clears them on the next tick. Nothing here is a lock, a file, a socket or a row, so there is nothing to leak. |
| 7 | **Perception restart with the hold set** | process exits | the hold is two in-memory floats; it **dies with the process**. Fail-open. It also destroys the counters, which C.1 already records as the cost of a perception restart. |
| 8 | **A second wake arrives while held** | chained holds | `_wake_hold_until` is **refreshed, never stacked**, and `_wake_hold_first_at` caps the chain (E.5). Unbounded refresh is exactly how a bounded hold becomes a permanent one. |
| 9 | **A wake storm** (a person pacing in and out) | many wakes | the chain cap fires, `wake_hold_chain_capped` counts it, and SEV describes again even though a wake is outstanding. Fail-open, deliberately. |
| 10 | **The knob is off** (`PERCEPTION_SEV_WAKE_HOLD=0`) | never set | the setter is a no-op; today's behaviour byte for byte. Default **on**, read once at start like `PERCEPTION_SEV` (`tick.py:1257`, `:1281`), with C.1's caveat that turning it off costs a perception restart. |

**The rule the table encodes:** *every path that sets the hold ends at the same
clear.* There is one setter, one deadline, and no path whose clear depends on
another process, another thread, a file, a socket, a row, or a probe that the
hold itself suppresses. **Nothing but the deadline is load-bearing**, and rows
2, 4 and 7 are the proof that it has to be that way — in each of them the brain
is either silent, absent or answering 267 seconds late.

**The check must be seen to fail before it is trusted.** Per this repo's rule,
the deadline is driven once, before landing, against a wake row the brain never
consumes (a wake minted with the presence consumer disabled): the hold must be
seen to set, to suppress at least one describe, and to release on its own with
`wake_hold_expired` incremented. A deadline that has only ever been exercised on
the happy path is a deadline nobody has tested.

---

## E.5 — the deadline, and what it costs when it fires early

**`WAKE_HOLD_S = 12.0 s`**, and the chain cap **`WAKE_HOLD_CHAIN_S = 24.0 s`**
from the first set.

### Why 12

| bound | value | source |
|---|---|---|
| must cover the typical lead | p50 **5.81 s**, p90 **9.78 s** | `wake` row → PENDING, n=69, E.2 |
| must be far under the silence fault | **75 s** | `SILENT_AFTER_S`, `sev.py:375` |
| must be short against the decline latency | declines land at **46–267 s** | `wake_delivered` `spoke=0`, n=5 |
| a describe it must outlive | `call_ms` p50 **3,579 ms** | A.1.2 |

12 s covers p90 of the lead with margin for one describe's worth of jitter, and
is 6× under the fault surface. The chain cap at 24 s means the worst case a wake
storm can produce is **24 s of blindness**, still 3× under 75 s.

### What an early fire costs

**Exactly today's behaviour for that wake, and nothing worse.** When the
deadline fires before the brain has submitted (the ~10 % of wakes with a lead
over 9.8 s, and the 6.5 % the brain declines), SEV resumes describing and the
turn — if it comes — may land inside a describe, which is the situation that
exists today. **The hold is a strict improvement bounded by its own deadline; it
can fail to help but it cannot make a turn slower.** That asymmetry is the
reason to prefer a short deadline over a long one when the evidence for the
benefit is as weak as E.0.3 shows it to be.

### What a late fire costs

A deadline long enough to cover the 64.75 s tail would blind SEV for over a
minute at the exact moment a person arrived — **the event SEV most wants to
describe** (B.1's verdict on L3′ says the same thing about presence gating) —
and would run into `SILENT_AFTER_S`. It is not offered.

### The measured price of the hold itself

For the 69 matched wakes, the span from the `wake` row to the run's terminal is
p50 **10.1 s**, p90 24.0 s, max 68.9 s, **901 s in total over 6.1 days**. Event
describes that *started* inside those spans: **16**, i.e. **2.6/day**. Scaling
by this file's own 4.14× invisibility factor gives **~11 describes/day**
suppressed out of **5,463** — **about 0.2 %**, and about **148 s/day** of SEV
being quiet, **0.17 % of the day**. With a 12 s deadline the real figure is
lower still, because the hold ends at the deadline and not at the run's terminal.

**This is a cheap hold.** Its cost is not engine time; its cost is *which*
describes it declines — the arrival ones.

---

## E.6 — expected exposure after, with the arithmetic

Visible exposure since the abort shipped (2026-09-20T21:44:45Z → 2026-09-25T06:06Z),
turns with a `ttft_ms` — **the denominator A.2 names**, so the percentages below
and A.2's 3.1 % are the same figure:

| class | n | in flight at PENDING | exposure |
|---|---:|---:|---:|
| voice (priority 100) | 217 | **0** | **0.0 %** |
| presence wakes (`gates:not-voice`) | 44 | **8** | **18.2 %** |
| **pooled** | **261** | **8** | **3.1 %** |

Taking each of the eight and asking where the `wake` row sat relative to the
describe's own start (`e10.py`):

| turn PENDING | describe started, rel. PENDING | `wake` row, rel. PENDING | covered by |
|---|---:|---:|---|
| 2026-09-21T03:15:12.135Z | −2.91 s | −1.24 s | **abort** (1.67 s in, ~9.9 s remaining) |
| 2026-09-22T00:32:51.825Z | −0.50 s | −5.83 s | **hold** |
| 2026-09-23T20:34:35.408Z | −2.38 s | −4.22 s | **hold** |
| 2026-09-24T00:59:12.449Z | −1.08 s | −9.46 s | **hold** |
| 2026-09-24T01:11:52.815Z | −0.50 s | −52.14 s | hold — **but 52 s is past a 12 s deadline; NOT covered** |
| 2026-09-24T03:10:00.163Z | −1.54 s | −7.50 s | **hold** |
| 2026-09-24T15:36:30.650Z | −2.83 s | −2.24 s | **abort** (0.59 s in, ~5.4 s remaining) |
| 2026-09-25T01:43:33.672Z | −1.63 s | −7.68 s | **hold** |

**Arithmetic: 7 of 8 covered — 5 by the hold, 2 by the abort — and 1 lost to the
12 s deadline.** Visible presence-wake exposure **18.2 % → 2.3 % (1 of 44)**;
pooled **3.1 % → 0.4 %**. Raising the deadline to 60 s would take it to 8 of 8
and cost 60 s of possible blindness per wake; **it is not recommended**, and the
one row it buys is the argument for how little is at stake.

**Three honest deflations of that number.**

1. **It is a fit, not a prediction.** These are the same eight rows the design
   was built from. What generalises is the mechanism — the `wake` row precedes
   the request by p50 5.8 s on **69 of 69** matched wakes — not the 7/8.
2. **The visible eight are a sixth of the truth.** 76 % of describes leave no
   row, so the real presence-wake exposure is larger: 18.2 % visible against
   event describes' 6.1 % occupancy, scaled by all-describe occupancy 22.4 %,
   gives an estimate around **two thirds of presence wakes beginning inside
   some describe** — *if* invisible describes cluster around an arrival the way
   visible ones do, which **nothing today can check**. Part D's per-describe row
   is what would check it. The hold acts before the call, so it removes the
   invisible exposure as well as the visible.
3. **Removing exposure is not the same as recovering latency.** See E.8.

---

## E.7 — what this does NOT fix, plainly

* **It does not cover a describe already running when Ryan starts speaking.**
  That is the abort's job, the abort already does it — `sev_aborted` 70
  all-time, `onset_to_read_ms` p50 119 ms, 66 of 70 matched to a run — and
  since it shipped, **0 of 217** of Ryan's voice turns have begun inside a
  visible describe. Nothing in Part E touches that seam.
* **It does not cover a turn perception cannot see coming.** A console or web
  turn, an inner-voice proposal (`iv_proposal_deliver`, 1 of 70), a ritual, a
  scheduled job: no VAD onset and no perception `wake` row, therefore no hold.
  The brain-side half of E.2 would be the only way to reach those, and it buys
  the abort and not the hold.
* **It does not touch the 22.4 % of the engine's day that describes occupy.**
  That is Part B, and B.1's replay found **no cheap pre-filter**: the only
  zero-miss lever (presence-gating the motion path, L3′) saves **4.7 %**, and
  every lever that saves materially deletes 10–68 % of real events.
* **It does not make a describe cheaper.** It moves it, and the moved describe
  still costs ~3.2 s of engine inference when it runs.
* **It does not describe the arrival.** The hold's real price is that the
  describe it declines is the one that would have said a person walked in —
  the same tension B.1 records against L3′.
* **It does not give anyone a per-describe row.** A.2's arm at n=5, the
  contaminated control, and the 4.14× under-report all stay exactly as broken
  as they are. That is Part D.

---

## E.8 — honest limits

* **Do not claim the hold recovers 1,230 ms per affected turn.** It cannot:
  +1,230 ms is the pooled figure, and split by admission class it is **+1,238 ms
  on voice turns, whose exposure is already zero**, and **+338 ms on the
  presence wakes this hold protects — z = 0.13, CI [−15,097, +7,124] ms, MDE
  3,501 ms at n=13 vs 35.** The presence-wake arm is consistent with **no cost
  at all**. The defensible claim is the one about exposure, not about
  milliseconds: *this removes ~7 of the 8 remaining collisions, on a class of
  turn where the latency cost of a collision has never been measured with
  enough power to see it.*
* **+1,230 ms remains a floor** on the pooled arm, because the control is
  contaminated by the 76 % of describes that leave no row, which biases the
  delta toward zero.
* **Contention is still not separated from common load**, and for this class it
  is *worse* than A.2 says: a presence wake and the describe it collides with
  share a cause (the arrival), so the 663 ms/s regression on remaining describe
  time is confounded by the arrival burst itself, not merely by ambient load.
* **What would separate them**, in order:
  1. **Part D's per-describe row.** Every call's `started_at` + `call_ms` makes
     the in-flight interval knowable for all 5,463 describes instead of 1,300,
     lifts the presence-wake arm's n by roughly 4×, and de-contaminates the
     control. Without it, no arm in this family can reach its MDE.
  2. **An interleaved control**, per this repo's rule that a control is
     interleaved with its arms in one sequence and a small-count line is read
     as a difference only against one: a describe fired at a **known offset**
     before a synthetic wake turn, arms alternating, with the instrument on the
     **turn's** TTFT. This is a bench, in a window Ryan gives, on a bench
     session the Pi does not speak — never on the live session.
  3. The arm results 54 A.2 named and nobody has run: a describe fired at a
     known offset into a live turn's **decode**, instrumented on the turn's
     inter-token gap. It bounds the cost of the *other* direction and is what
     `BRAIN_SPEECH_ONSET_END=first_delta` is waiting on.
* **Untested until it runs**, recorded here rather than left to be discovered:
  the deadline's expiry path (E.4 rows 2, 4, 7) has never been exercised,
  because no such hold exists; the chain cap has never been exercised; and the
  abort's new `wake` regime has never fired. All three are first-exercise
  branches and the results file that lands them says so.

---

## E.9 — what Parts A and B of this file the source contradicts

Recorded here because this file is the record, and it is a claim about a live
system.

1. **A.1.4(ii), "SEV launches into [the STT-finalisation] window … both gates
   read clear."** The source says otherwise: `brain/speech_onset.py:272-296`
   sets busy at the first voiced frame and `:336-353`, `:426-435` are the only
   clears, so `_onset_read` stays busy **through** STT finalisation. And the
   eight cases never involved speech: all eight are `gate='gates:not-voice'`,
   `admission_priority=30`, `turns.source IS NULL`, `turn_admitted`
   `trigger='presence'`. **The gap named in A.1.4(ii) does not exist and was not
   the cause.**
2. **A.1.4(ii) and A.2 pool two admission classes.** 320 voice turns and 64
   `gates:not-voice` share one population. Split, the exposure is 0.0 % and
   18.2 %, and the +1,230 ms belongs to the class with zero exposure. This is
   the repo's "a table with a column that separates the populations" fault, and
   it survived into the file's headline.
3. **"the abort is working — but 8 is not 0" understates it.** For the turns the
   abort is for, it **is** 0: 0 of 217 since it shipped. The eight are turns the
   abort was never aimed at.
4. **B.2's item 5** proposes "a gateway-published 'a turn is being transcribed'
   state, or extending `voice.speaking`'s window across STT finalisation" as the
   cheap fix. Neither would have touched any of the eight: no transcription was
   happening. The lead exists only in perception's own process.
5. **What the file got right, and it is most of it.** The describe-interval
   construction, the 25 / 8 / 2,014 / 784 / 280 figures, the ±10 s control, the
   eight rows' start offsets and remaining times all reproduce exactly from an
   independent script (`e3.py`, `e7.py`, `e10.py`). The extraction is sound; the
   attribution was not.

---

# Task 106 Part D (WRITE half) — gx10-1, in a worktree

Written 2026-09-25 06:5xZ (`date -u`, this box). **Nothing restarted, nothing
signalled, no commit and no `git add` in `/home/ryan/Repos/Hexapod`.** All work
in `git worktree` `/dev/shm/hexapod-106d`, branch `task106d`, off `45139cbd` and
merged onto `6da78b8a` (which carries Part E above), then `0f31d9cf`, then
`2253c33d`, with the receipts retaken after each -- a merge taken after a
receipt voids the receipt (CLAUDE.md).
perception has been up since 2026-09-24T08:24:30Z throughout and its child pid
did not change; the brain was not touched.

**Ryan's ruling, taken mid-task and acted on:** *"I don't think anything can
avoid this cost if we want to capture SEV events, just mitigate for it when
speech is detected if it will interfere with an exchange."* So no B.1 lever is
pursued here, the engine cost is accepted, and the two deliverables are (1) the
runtime PAUSE, so a bench can quiet the engine without the restart that resets
every SEV counter, and (2) the per-describe ROW, which is what makes the
mitigation measurable. `non_event_reason` ships as one enum field rather than a
research programme: its justification is now that a label meaning two things is
a bad label, not that it decides how to cut engine time.

**Privacy.** No `turns.text`, no `partial`, no scene text and no `SELECT json`
is in this file or on the new row. Store opened
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`, `uri=True`, columns
selected by name, for the D.5 verdict only.

## Files touched

| file | what |
|---|---|
| `perception/src/perception/sev.py` | the split, the `sev_call` row, the bounded `call_ms`, the reconciliation counters, the pause, `DROP_CALL_FAILED` |
| `perception/src/perception/row_keys.py` | `SEV_CALL`, `SEV_PAUSED`, `SEV_RESUMED`, the `sev_call` surface and its 24 keys |
| `brain/src/brain/row_keys.py` | the mirror, key for key (`test_row_keys.py` holds the two modules equal) |
| `tests/rules/test_perception_part_d_sev.py` | new, 33 tests |
| `tests/rules/test_row_keys.py` | the `sev_call` round-trip fixture |
| `tests/rules/test_sev_speech_onset.py` | `complete()`'s third value at three call sites and on the stub engine |

## D.1 — `non_event_reason`, and how a reader uses it

`filter_event` returned `FILTER_NON_EVENT` from **two** `return` statements and
labelled them identically. It now returns a third value:

| condition | `non_event_reason` | what it says |
|---|---|---|
| `not event or not event.strip()` | **`no_event_line`** | the reply carried **no EVENT line at all**. The fix is the **PROMPT** (or `MAX_TOKENS`). |
| `_NON_EVENT.match(text)` | **`model_none`** | the model looked and **said nothing changed**. The fix is the **TRIGGER**. |

Two fields on the same row narrow `no_event_line` further, and both were
dropped on every filtered describe before this part:

* **`form`** — `lines` / `loose` / `prose` / `none`. `parse_reply`'s prose rung
  leaves `event=None` **by construction**, which is why `form` reads `lines` on
  6,240 of 6,240 `sev_event` rows all-time: a reply that drifted out of the
  asked-for shape is invisible in today's record and lands in `no_event_line`.
* **`finish_reason`** — `length` means the 256-token ceiling cut the reply, and
  the reply is DOING, then EVENT, then SIGNIFICANCE, so a truncation loses the
  EVENT line. Returned by the client rather than inferred (task 88's rule).

**The reader's query**, once the row has run for a window:

```sql
SELECT json_extract(json,'$.non_event_reason') AS why,
       json_extract(json,'$.form')             AS form,
       json_extract(json,'$.finish_reason')    AS finish,
       COUNT(*)
  FROM ledger
 WHERE source='perception'
   AND json_extract(json,'$.event')='sev_call'
   AND json_extract(json,'$.result_class')='non_event'
   AND ts >= '<iso start>' AND ts < '<iso end>'
 GROUP BY why, form, finish ORDER BY 4 DESC;
```

`model_none` dominating ⇒ the trigger is firing on things the model does not
call events, and the lever is the trigger (results 106 B.1's table, with its
miss column). `no_event_line` dominating ⇒ the prompt or the ceiling, and no
trigger change touches it; `form='prose'` and `finish='length'` then say which
of those two. **It is one ratio over one window and no new instrument.**

## D.1 — the row

`sev_call`, one per describe, written for an event as well (so it is one
instrument with a labelled subset, not two), joined to `sev_event` on `id`.
Modelled on `gist_call`: 24 keys, ~440 bytes, **chars and never the sentence**.
At the measured 5,463 describes a day that is **+1.8 MB/day** against a ledger
already writing 18–25 MB/day.

`event at ts id describe_n result_class non_event_reason form raw_chars
event_chars started_at call_ms prompt_tokens completion_tokens finish_reason
trigger fire_at gate_motion motion clip_frames clip_bytes emitted tier priority`

Three notes a reader needs:

* **`gate_motion` did not exist anywhere.** It is the number the trigger
  compared against `MOTION_THRESH` — `score_sequence` over three grays. `motion`
  is the CLIP score over ~8 grays spanning 4.0 s. They are different quantities
  on different windows; 58 % of the day's real events read below 8.0 in the
  second column, and a lever tuned on it would delete 754 events (results 106
  B.1, L6). Both are on the row and a test asserts they differ.
* **`describe_n`** is `described`'s value for that call, so
  `count(rows) == max - min + 1` over an epoch and a gap is a lost row.
* **A failed call leaves no `sev_call` row**, because `described` is not
  incremented for it either. It leaves a `sev_dropped` row. So
  `count(sev_call) == described` holds in both directions.

## D.4 — the pause: mechanism and why

**A small JSON file on tmpfs, re-read on every tick**, default path
`$XDG_RUNTIME_DIR/hexapod/sev-pause` (`PERCEPTION_SEV_PAUSE_PATH` moves it),
checked in `SevStage.__call__` **before the gate** and after the buffer pushes.
Set and cleared with `perception.sev.set_pause(True, why=…, for_s=…)` /
`set_pause(False)`, which writes `tmp`+`os.replace`.

**Why this and not the alternatives:**

* **Not `PERCEPTION_SEV`** (`tick.py:992`, read at `:1257`): read once at
  process start, so using it costs a perception restart — which resets every
  SEV counter (the instrument the bench window is measured with), rebuilds the
  gallery and persons bookkeeping, and blinds the robot.
* **Not a signal**: a toggle has no state to read back, a lost or doubled
  signal leaves the robot's eyes in a state nobody can query, and the brief
  forbids signalling the live process. A file can be `cat`-ed.
* **Not the brain's `knobs` table**: **perception does not read it today** and
  nothing in perception is brain-side (`knobs` holds 15 rows, all
  `gate.*`/`turn.*`/`robot.*`/`tts.*`). Adding that read would put the robot's
  EYES behind a store round trip at 15 Hz and couple perception to the brain's
  restarts — the same objection results 106 B.2 raised against routing
  describes through the gateway.
* **The shape is `speech_onset`'s**, deliberately: same atomic rewrite, same
  lock-free read. **Measured in the worktree on this box, 2026-09-25 07:0xZ**,
  20,000 reads per arm through `PauseReader.read` itself (the `read_us` the
  reader already stamps on every state), file on `/dev/shm`:

  | arm | p50 | p99 | max |
  |---|---:|---:|---:|
  | **absent** — the live default, every tick | **2.66 µs** | 6.08 µs | 1,099.81 µs |
  | paused — a bench window | 6.34 µs | 9.66 µs | 273.63 µs |

  At `PERCEPTION_PULL_HZ` 15 that is **40 µs a second, 0.004 % of a core**, on
  a tick whose gate below it decodes a frame and scores three grays. The max
  is a scheduler artefact of a 20,000-iteration loop, not a stall the tick
  would see; it is quoted because a p50 without its tail is half a figure.

**It defaults to ON and it EXPIRES.** Absent, unreadable, unparseable, wrong
schema, no `written_wall`, or past `until_wall` — every one reads **RUNNING**.
A file with no `until_wall` expires `PAUSE_MAX_S` (1800 s) after its stamp. A
bench that crashes with the file written cannot blind the robot for a night;
it costs half an hour at worst.

**What a pause does and does not do.** The buffer goes on filling (so the first
clip after a resume has its full 2.0 s pre-roll) and `_note_presence` goes on
running (so the low-fire's empty-room clock is not manufactured by the pause).
Everything from the gate down is skipped, and an already-armed clip is thrown
away rather than fired stale on resume (`paused_disarmed`). **No counter is
reset.** One `sev_paused` row per edge and one `sev_resumed` per edge, never per
tick, because `described` flat across a window is otherwise indistinguishable
from a dead detector — 15.9's silent death.

**The silence fault gets a third floor.** `_check_silence` already treats a
deliberate low-fire skip as proof the tick ran and the stage chose not to call
(task 47); a pause is the same proof. Without it a ten-minute bench pause writes
a `sev_silent` row every 60 s about a detector doing what it was told, and then
goes on writing them after the resume. Driven both ways.

## D.2 — `call_ms` bounded

`SevCounters.call_ms` was a plain `list[float]`, appended once per describe and
never read or trimmed: the only unbounded series in a dataclass whose every
other series is a bounded `deque`, and sitting one field below an
`onset_to_read_ms` whose own docstring says *"Bounded, like every other
in-memory series here"*. It is now `deque(maxlen=CALL_MS_MAX)` with
`CALL_MS_MAX = 256` — the same bound as `ONSET_LATENCY_MAX`, about the last 61
minutes at 252.1 describes/h. **And it is now read**: `call_ms_p50`,
`call_ms_max` and `call_ms_held` ride `describe()["counters"]`, because a
bounded series nobody reads is still a series nobody reads.

## D.3 — `described` reconciled

`filtered` counts only the non-`non_event` filters, so the true identity was
`described == events + filtered + filtered_non_event`, which none of those three
names says. Neither is renamed (a rename changes a live counter's meaning for a
spelling). Added instead:

* **`filtered_all`** — every filtered describe, so `described == events +
  filtered_all` holds without the reader knowing what `filtered` excludes.
* **`non_event_no_event_line`** and **`non_event_model_none`**, whose sum is
  `filtered_non_event` — asserted, so a third condition added to `filter_event`
  without a name fails a test instead of silently rejoining the bucket.
* **`describe_n` on the row**, the arithmetic per row rather than per counter.

## D.5 — `sev_dropped`'s silence: **the writer is not broken**

The rows stop at 2026-09-24T04:34:51Z. **The zero means "nothing dropped".**

Query (read-only, 2026-09-25 06:4xZ):

```sql
SELECT json_extract(json,'$.reason'), COUNT(*), MIN(ts), MAX(ts) FROM ledger
 WHERE source='perception' AND json_extract(json,'$.event')='sev_dropped'
 GROUP BY 1;
-- ('call_failed',     2264, 2026-09-19T23:21:08.629Z, 2026-09-22T16:58:43.007Z)
-- ('too_few_frames',     5, 2026-09-20T22:17:40.166Z, 2026-09-24T04:34:51.169Z)
```

and, from the newest `tick_summary` of the live epoch
(`ts 2026-09-25T06:33:44.024Z`, perception up since 09-24T08:24:30Z):

```
clips_dropped 13 | dropped_speech_abort 13 | dropped_too_few_frames 0
dropped_egomotion 0 | dropped_no_cv2 0 | dropped_mux_failed 0
dropped_speech_held 0 | rows_lost 0 | described 5675
```

**All 13 of the epoch's `clips_dropped` are aborts**, and an abort writes
`sev_aborted` (70 all-time, newest 2026-09-25T05:46:10.943Z), not `sev_dropped`.
The 2,264 `call_failed` rows are the engine outages of tasks 54/55 and the
engine has not dropped a SEV call since. Nothing is broken; the paths are idle.

**Two real faults found while establishing that, and both fixed:**

1. **`call_failed` was a bare string and is not in `DROP_REASONS`.**
   `describe()["counters"]` builds `dropped_<reason>` by iterating
   `DROP_REASONS`, so **the dominant drop reason — 2,264 of 2,269 rows ever
   written — had no counter at all**, while the four that have fired five times
   between them did. `by_drop` grew the key at runtime and nobody could query
   it. Now `DROP_CALL_FAILED`, in `DROP_REASONS`, with a counter.
2. **`clips_dropped` is not the count of `sev_dropped` rows** and no field said
   so. `describe()["counters"]` now publishes `sev_dropped` — the sum over
   `DROPPED_ROW_REASONS`, the five that actually write that row — beside
   `sev_held` and `sev_aborted`, which already count their own rows under their
   own names. A reader comparing a counter to the ledger now has a counter that
   counts the same rows, and `ledger.dropped_rows` on `describe()` says it in
   words.

## The contract, and the lint

**`perception.sev` is NOT a contracted row.** `docs/contracts/store.md`'s
perception section (the "The transport is the `ledger`" block, lines 485–535)
contracts exactly four things: the `wake` row, the four room-event rows, the
`wake_delivered` row and `state.mind.presence_wakes`. `grep -rn sev
docs/contracts/` returns **two hits, neither about SEV** (`console-api.md:635`
"seven stages", `body-protocol-v2.md:89` "several seconds"). **Checked, not
assumed: no contract change is required and none was made.**

**The row-keys registry DID need the new keys**, because `sev_event` is a
declared surface and `SEV_*` is mirrored in both modules. Added: `SEV_CALL`,
`SEV_PAUSED`, `SEV_RESUMED` (all three into `PERCEPTION_EVENTS`, so the lint
forbids them as bare strings in registered files), the ten new key constants,
`SEV_CALL_WRITES`/`SEV_CALL_READS`, and `SURFACES["sev_call"]` — in
**perception/row_keys.py and brain/row_keys.py both**, since
`test_the_two_keys_modules_agree` parametrizes over every uppercase name.
`SEV_CALL_READS` is **declared and unexercised**, the same state
`SEV_EVENT_READS` was in between task 42 B and C, and recorded as such.
None of the ten new keys collides with a literal in any of the 20 registered
files (checked file by file before they were named).

`tools/row_keys_lint.py` in the worktree: **`20 registered files clean; 2
line(s) carry '# row-keys-lint: ignore'`, rc 0.** `ruff check .`: **All checks
passed** (the two pre-existing `tests/rules/test_context.py` errors were fixed
upstream by `a892da88`). And a `sev_call` fixture was
added to `tests/rules/test_row_keys.py`, so the round trip asserts
`set(row) == SEV_CALL_WRITES` against the **real writer** — without it the
surface would have been declared with nothing holding the writer to it, which
is the fault that file exists for.

**The whole `tests/` tree**, this worktree against a pristine **`2253c33d`**
checkout with the identical sparse set, **2026-09-25 08:0xZ, with NO `cv2` on
either side — the mode `make test` runs in** (the earlier pass of this was
taken with the overlay on both sides and is superseded; see the fault below).
The live tree moved three times while this part was being written (`45139cbd`
→ `6da78b8a` → `0f31d9cf` → `2253c33d`, the last two carrying task 108's
`brain/row_keys.py` and `tests/rules/test_row_keys.py` — both files this part
also touches), and the branch was merged onto each and the receipt retaken,
because a merge taken after a receipt voids the receipt. Every merge
auto-resolved except the first, whose one conflict was this results file
(Part E had been appended to it) and was resolved keeping both halves:

```
cd <tree> && PYTHONPATH=<tree>/{perception,brain,mind,body}/src \
  .venv/bin/python -m pytest tests -m "not slow and not live" -q -p no:randomly
```

| tree | passed | skipped | FAILED/ERROR lines |
|---|---:|---:|---:|
| pristine `2253c33d` | 6,090 | 133 | 104 |
| this branch | **6,143** (+53) | 133 | **104** |

**The failure sets are identical — `comm` on the sorted id lists returns
nothing in either direction — and `test_perception_part_d_sev.py` contributes
zero of them.** The 104 are sparse-checkout artefacts (`bench/36/…/
tolerance.json`, `console/`, `deploy/` absent), verified by reproducing one on
the pristine tree; they do not exist in the full live tree.
`tests/rules/test_perception_sev.py`, which genuinely needs the overlay, was
re-run WITH it and is 34 passed. `make test` was NOT run here; that receipt is
the worker session's, on the live tree.

## Must-fail receipts

Every assertion was driven against input that must fail it. Five of them are
tests in their own right (`*_seen_to_fail`), because a receipt that lives only
in a transcript is not a receipt:

| what | how it was made to fail | red |
|---|---|---|
| the non-event split | `test_the_split_is_seen_to_fail_against_the_pre_fix_labelling` reimplements the pre-fix `filter_event` and asserts the two replies are **indistinguishable** under it | yes |
| the privacy check | `test_the_privacy_check_is_seen_to_fail_on_a_row_that_carries_the_text` puts the sentence in a **nested** block, the shape a key-by-key check misses | yes |
| the `call_ms` bound | `test_the_bound_is_seen_to_fail_against_a_plain_list` grows the pre-fix `list` to `CALL_MS_MAX + 500` | yes |
| the pause | `test_the_pause_is_seen_to_fail_when_the_check_is_removed` runs the same grays and the same clock with `pause_enabled=False` and asserts the gate **fires** | yes |
| the pause's expiry | `test_the_expiry_is_seen_to_fail_against_an_unbounded_pause` reads the same file with `max_s=1e9` and asserts it is **still paused a day later** | yes |
| the silence floor | `test_the_silence_floor_is_seen_to_fail_without_the_pause_stamp` clears `_last_pause_tick_at` each tick and asserts `sev_silent` **is** written | yes |
| the `sev_dropped` counter | `test_the_legibility_is_seen_to_fail_against_clips_dropped` asserts `clips_dropped - sev_dropped == 13`, the live epoch's own disagreement | yes |
| the pause sitting BEFORE the gate | the check moved to AFTER the gate (the paused branch scores `score_sequence` and throws the result away) → `assert 23 == 3`, "a paused tick scored the gate" | yes |

**All of the above re-driven 2026-09-25 07:3xZ with NO `cv2` on the path at
all** (`run-plain.sh`), which is the mode `make test` runs in — see the
correction below.

## The fault in this part's own receipt, and its root cause

**Two of these tests were green in the worktree and RED in the live tree**, on
`ModuleNotFoundError: No module named 'cv2'` at `sev.py`'s `motion_and_shift`:
`test_a_paused_stage_never_fires_and_never_reaches_the_engine` and
`test_the_pause_is_seen_to_fail_when_the_check_is_removed`. Both drove
`SevStage.__call__` with an UNPAUSED control arm, so both reached the gate —
`score_sequence` → `motion_and_shift` → `import cv2` for `phaseCorrelate`.

**The cause was my own test runner, not the sparse checkout.** Following
CLAUDE.md's overlay rule I had written the overlay INTO the command — cv2
resolved out of the uv cache onto `PYTHONPATH` — because
`tests/rules/test_perception_sev.py` carries `pytest.importorskip("cv2")` and
genuinely needs `make test-overlay`. I then ran *everything* under it,
including the baseline comparison, so both sides of my whole-tree diff had
opencv and agreed with each other about the wrong environment. **The rule says
name the overlay a tool needs; it does not say run the whole suite under it,
and an overlay applied more widely than the tool that needs it hides exactly
the tests that should not be using it.** A second runner (`run-plain.sh`,
`bench`-side under the scratchpad) now exists for the `make test` mode and
reproduced the live tree's failure on the first try.

**Corrected 2026-09-25 ~11:2xZ (records task).** Both runners are now in the repo
at `bench/106/gx10-1/run-plain.sh` and `run.sh`, with `rk_block.py`, `rk2.py`,
`dropq.py`, the ten `.ids` failure-set receipts and the 08:04Z pair of whole-tree
captures. One caveat on the captures, recorded in `bench/106/gx10-1/README.md`:
they end inside `short test summary info` without pytest's final
`N passed, M skipped` line, so the **+53** delta and the 104-item failure set
reproduce from them and the absolute 6,090 / 6,143 / 133 do not.

**The repair is option 1 — the tests no longer reach `cv2` at all**, so they
stay in the default receipt. `score_sequence` is replaced at the module by
`_gate`, a context manager, exactly as `_describe` already replaced
`build_clip`; everything between them is the production path. **The
`importorskip` fix was available and was not taken**, because it would have
made `make test` green while silently dropping the pause guard — and one of
the two is a `*_seen_to_fail` receipt, which skipped is a receipt nobody
takes.

**The repair made the guard stronger, not weaker.** `_gate` yields its own
call log, so the paused arm now asserts the gate function was **never called**
— which is what "checked in `SevStage.__call__` before the gate" means —
instead of inferring it from a counter that did not move. A pause that ran the
gate and discarded the result passed the old test; it is the new mutant in the
table above and it fails at `assert 23 == 3`.

**And the file's own header said "No overlay: nothing here … calls `cv2`" the
whole time it was false.** The header now names both overlay functions, why
each is replaced, and that the claim was once wrong — a docstring asserting a
property nothing checks is the reader-with-no-writer fault in prose, which is
the one a test cannot catch (CLAUDE.md, task 38's pre-flight).

Three more were driven by hand in the worktree and restored (transcript
receipts, recorded here because the code no longer carries them):

* `describe_n` removed from `_call_row` → `test_row_keys.py::
  test_the_writer_writes_exactly_what_is_declared[sev_call]` **red** ("the
  writer declares ['describe_n'] that it does not write"). Restored, green.
* `filter_event`'s `NON_EVENT_SAID_NONE` changed to `NON_EVENT_NO_LINE` →
  `test_the_two_non_event_conditions_are_told_apart` **red** and
  `test_the_non_event_split_sums_to_the_bucket_it_split` **red**. Restored.
* `c.filtered_all += 1` deleted → `test_described_reconciles_against_the_row
  _and_against_the_counters` **red** on `described == events + filtered_all`.
  Restored.

**Power/coverage line, said rather than implied:** every test here is
deterministic and offline; none is a sampled measurement, so no n or MDE
applies. What they do **not** cover is the live path end to end — no describe
has run through this code on the robot's engine, and the first perception
restart that publishes it is the first exercise. Two rules are **untested until
then**, and are recorded as untested rather than as implemented:

1. **The pause has never been read from the real `$XDG_RUNTIME_DIR` path on
   this box.** The directory exists (the onset channel lives in it) but no
   `sev-pause` file has ever been written there.
2. **`gate_motion` has never been non-`None` on a live row.** `_assemble` has
   put `gate` in the job since task 42; the tests hand it a `MotionScore`
   directly, and the first live describe is the first time the real one rides
   a row.

## What in the findings the source contradicts

1. **Results 106's "Smaller things noticed" says `sev_dropped` is "not
   investigated" and leaves open whether the zero means nothing-dropped or
   nothing-recorded. It means nothing-dropped**, and the line that would have
   settled it was already in the same file: `clips_dropped` is 13 in the epoch
   and `sev_aborted` is 13 in the epoch. The two numbers are the same number.
2. **Results 106 B.2 proposes `result_class ∈ {event, non_event_empty,
   non_event_said_none, camera_narration, ego_narration, static_onset}`.**
   Shipped differently and deliberately: `result_class` is `event` or a member
   of `FILTERS` — **exactly `by_filter`'s keys** — and the split lives in its
   own `non_event_reason` field. Folding the split into the enum would have
   made the row's classes no longer reconcile 1:1 against the counters on
   `tick_summary`, which is the only cross-check the row has.
3. **Results 106 B.2 prices the row at "+4,143 rows/day".** It is **+5,463**:
   the row is written for an event describe too, so the increment is every
   describe, not every describe that leaves no `sev_event` row today. The
   byte figure is unchanged in order (+2.4 MB/day at 440 bytes, against the
   quoted +1.82 MB).
4. **`call_failed` is not in `DROP_REASONS`** — results 106 A.1.1 reports
   `calls_failed = 0` for the epoch and never had to look, but the counter it
   would have reached for on a bad day (`dropped_call_failed`) has never
   existed, on a reason holding 2,264 of the 2,269 `sev_dropped` rows on this
   box. Found by implementing D.5, not by reading the findings.

---

## D.6 — the first reading of `non_event_reason`, live (2026-09-25 12:4xZ)

The first read of the field D.1 added, off the live store since the perception
publish at **08:22:31Z** (`systemctl --user show perception -p
ActiveEnterTimestamp`). Read-only, named columns only.

```sql
SELECT COALESCE(json_extract(json,'$.non_event_reason'),'<absent>') AS reason,
       json_extract(json,'$.result_class') AS result_class,
       json_extract(json,'$.trigger')      AS trigger,
       COUNT(*) AS n
FROM ledger
WHERE source='perception'
  AND json_extract(json,'$.event')='sev_call'
  AND ts >= '2026-09-25T08:22:31'
GROUP BY 1,2,3 ORDER BY n DESC;
```

**The split asked for: `model_none` 23, `no_event_line` 0, of n = 31 calls.**

| trigger | result_class | non_event_reason | n |
|---|---|---|---|
| lowmotion | non_event | `model_none` | 22 |
| motion | event | *absent* | 6 |
| lowmotion | event | *absent* | 1 |
| motion | camera_narration | *absent* | 1 |
| motion | non_event | `model_none` | 1 |

**n = 31 is one 11.7-minute occupied window, not a night.** All 31 rows fall
between 08:22:39.594Z and 08:34:21.439Z (span 701.8 s); `person.leave` is
written at **08:34:33.639Z** and there has been no `person.arrive` since, so
SEV has issued no describe in the four hours to 12:42Z. That is the low-motion
trigger's presence gate (`LOWFIRE_PRESENT`) doing what the RRRobot drift note
at `sev.py:142-154` records it failing to do there — silence with an empty room
is the designed behaviour here, not a stalled writer. Perception is alive
throughout (`gist_call` and `tick_summary` at 12:41:5xZ, unit up since
08:22:31Z, `NRestarts=0`), and SEV is not paused (`sev_paused` 08:23:10.810Z,
`sev_resumed` 08:23:51.095Z, nothing since).

**Do not read a distribution into this.** At n = 31 the useful statement is
categorical, not proportional, and one number in it is a negative with no
power: **`no_event_line` has never been written** — 0 of 31 in the window and 0
of 31 all-time, the field having existed only since this publish. The constant
is reachable in source (`NON_EVENT_NO_LINE`, `sev.py:1397`, reached on a reply
carrying no EVENT line, which `:1922` notes truncation can cause), so 0 is
"not yet observed", **not** "cannot happen". It needs a window with a
truncating reply in it before it means anything.

**One correction of the reading, caught in the crosstab.** The marginals are
23 `model_none` against 23 `lowmotion`, and 8 found-something against 8
`motion` — two exact ties that invite "every low-motion fire finds nothing,
every motion fire finds something". **The crosstab refutes it**: one `lowmotion`
call returned an event, and one `motion` call returned `model_none`. The
correspondence is 22 of 23 and 7 of 8, not 23 of 23 and 8 of 8. Equal totals
are not a pairing, and the only thing that distinguishes them is the joint
count — the same fault shape as reading a name mismatch off a directory
listing earlier the same day.

`gate_motion` separates the two triggers cleanly and consistently with the
8.0 threshold the docstring carries: every `lowmotion` row is ≤ 4.819, every
`motion` row ≥ 8.187, no row between.

**Not established here:** why 22 of 23 low-motion fires find nothing. B.1's
three candidate answers are untouched by n = 31; this window says only that the
field records the reason and that one of its two values has never been seen.

### D.6.1 — correction to D.6's wording (2026-09-25 14:4xZ)

D.6 says "silence with an empty room is the designed behaviour here". **That is
too broad, and the store refuted it two hours later.** Two `sev_call` rows
arrived at **14:37:39.079Z** and **14:41:02.227Z** with the room still empty —
no `person.arrive` at any point since the 08:34:33.639Z `person.leave`, checked
in the same call.

Both are `trigger='motion'`, `gate_motion` 8.17 and 9.841, i.e. above the 8.0
threshold; both `non_event` / `model_none`. The presence gate
(`_lowfire_allowed`, `sev.py:2595-2604`) is reached **only by the low-motion
trigger**. A motion trigger above threshold fires whatever presence says, which
is what D.6's own trigger table already showed and what its prose then talked
past.

The accurate statement: an empty room silences the **low-motion** trigger, not
SEV. The four-hour gap D.6 reports (08:34:21Z to 12:42Z) was real and was the
low-motion gate, but it ended the moment something moved hard enough, with
nobody there.

Running totals since the 08:22:31Z publish, as of 14:42Z: **n = 33,
`model_none` 25, `no_event_line` still 0.** The zero's standing is unchanged —
not yet observed, and now over a slightly larger window that still contains no
truncating reply.

This is the prose-qualifier fault: the *number* in D.6 was right and the
*sentence* generalised past it. A qualifier that says what a number means is
checked against the rows the same way the number was.

### D.6.2 — the day's split, and an engine-hour on an empty room (2026-09-26 01:53Z)

**Written into this file 2026-09-26 02:2xZ, having existed only in a message and
in `docs/tasks/106-sev-describe-cost-and-visibility.md:256` until then.** That is
the task 33 E.1 shape — a reading recorded in a brief and not in results — and it
was caught by an agent checking the citations this file's own D.6.3 rests on, not
by me. The numbers below are unchanged; only their home is.

**The split since the 08:22:31Z publish, n = 1,932** (the all-time control equals
it, correctly: the field is new):

| reason | result_class | n |
|---|---|---:|
| `model_none` | non_event | **1,782** |
| *absent* | event | 121 |
| *absent* | camera_narration | 29 |

By trigger: **motion 1,909** (1,760 non-event), **lowmotion 23** (22 non-event).
Overall non-event rate **93.4 %**, against 74 % on the first 31 rows.

**`no_event_line` is 0 of 1,933**, and at this n that is a negative with power
rather than a shrug: the rule of three puts the upper bound near **0.16 %**. The
constant remains reachable in source (`NON_EVENT_NO_LINE`, `sev.py:1397`;
truncation can reach it), so it is still "not yet observed" rather than
unreachable — but the truncation path is rare rather than unmeasured.

**AND IT IS NOT ONE OCCUPIED STRETCH.** His voice turns in the window: **9, all
between 16:40:14Z and 16:48:09Z**. Presence: 11 enters, 6 leaves, 1 reappear,
**last leave 18:23:33.256Z and nothing since**. Hourly: 08:31, 14:2, 16:141,
17:413, 18:408, 19:449, 20:159, 21:117, 22:90, 23:74, 00:37, 01:12.

**So after the room emptied: 1,286 describes over 7.47 hours, 1,264 finding
nothing, at a mean 2.78 s each — 3,570 s, or 59.5 minutes of Tier A on an empty
room.** Nearly an engine-hour in one evening to conclude 1,264 times that nothing
had changed.

**Reconciliation with D.6.3, because the two disagree by two rows and a reader
will subtract them.** D.6.3's occupied/empty table sums to 622 + 1,289 = **1,911**
motion rows; this section says **1,909** of 1,932. The readings were taken at
01:53Z and 02:0xZ respectively and two motion rows arrived between them. Benign,
and stated because an unexplained two is indistinguishable from an error in
either population.


### D.6.3 — what a presence gate or a raised threshold would cost (2026-09-26 02:0xZ)

For task 111 E.9, so Ryan decides with numbers. The window is the 08:22:31Z
publish onward; **occupied** is the two presence clusters read from the events
(`08:22:34.494Z → 08:34:33.639Z` and `16:39:54.945Z → 18:23:33.256Z`, the last
leave), **empty** is everything else. `trigger='motion'` rows only — the
low-motion trigger is already presence-gated and fired 23 times all day.

| | n | min | p10 | p50 | p90 | p99 | max | events |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **occupied** | 622 | 8.02 | 8.72 | **13.53** | 25.85 | 35.69 | 47.20 | **127 = 20.4 %** |
| **empty** | 1,289 | 8.00 | 8.24 | **10.46** | 20.04 | 28.85 | 38.32 | **22 = 1.7 %** |

**The yield differs twelvefold (20.4 % against 1.7 %) and `gate_motion` does not
separate them.** The distributions overlap through their whole range:

| threshold | keeps, occupied | keeps, empty |
|---:|---:|---:|
| 10.0 | 458/622 (73.6 %) | 677/1,289 (52.5 %) |
| 12.0 | 352/622 (56.6 %) | 533/1,289 (41.3 %) |
| 15.0 | 255/622 (41.0 %) | 323/1,289 (25.1 %) |
| 20.0 | 149/622 (24.0 %) | 131/1,289 (10.2 %) |

**So a raised threshold is the worse of the two candidates**, and by a wide
margin: at 20.0 it discards **76 % of the occupied calls** — the ones that yield
one event in five — to remove 90 % of the empty ones. There is no value of
`gate_motion` that keeps the room's events and drops the empty room's work,
because what moves in an empty room moves as hard as what moves in an occupied
one. The threshold is not the discriminator; **presence is.**

**And the 22 empty-room events say a presence gate would cost almost nothing
real.** Twenty-one of the 22 fall between **18:26:26Z and 18:40:42Z** — inside
seventeen minutes of the 18:23:33Z leave — and exactly **one** is later, at
**23:16:30.936Z**. By class: 18 `event`, 4 `camera_narration`; `event_chars`
23–67, all `form: lines`. So the empty room's events are overwhelmingly the tail
of a departure, not a room that keeps producing news; the single genuinely-later
one is the whole of what a presence gate would have lost in 7.5 hours.

Two of the 22 sit at `gate_motion` **8.509** and **8.339**, barely over the 8.0
threshold — so they would also be the first casualties of raising it, which is
the second reason that candidate reads worse the closer it is looked at.

**The cost this is weighed against** (D.6.2): after the 18:23:33Z leave, **1,286
describes over 7.47 hours, 1,264 finding nothing, 3,570 s — 59.5 minutes of
Tier A on an empty room.**

**Not decided here.** Ryan ruled on the SEV cost once already, and his words were
about interference with an exchange: *"I don't think anything can avoid this cost
if we want to capture SEV events, just mitigate for it when speech is detected if
it will interfere with an exchange."* An empty room at 20:00 has no exchange to
interfere with, so this is a different question and it is E.9's, not this file's.

**One instrument fault of mine, caught before it was reported.** My first pass
built the presence episodes by depth-counting enters against leaves, and read
**1,908 occupied against 2 empty** — the reverse of the truth. Enters are written
**per track**, not per person, so 12 opens against 6 closes never returned to
depth zero and every row after 16:39 counted as occupied. Caught because the
"empty" arm came back with n=2 against a span of seven hours, which cannot be
true. The split above uses the leave boundaries instead, which is what the
earlier D.6.2 reading used.
