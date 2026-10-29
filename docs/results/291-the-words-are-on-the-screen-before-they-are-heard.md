# 291: the words are on the screen a second or two before they are heard

Brief: `docs/tasks/291-the-words-are-on-the-screen-before-they-are-heard.md`,
planning session 2026-10-26 06:05Z, amended 2026-10-29 15:24Z (`3e8efcec`).
**Each box appends its own section and neither edits the other's.** gx10-2 owns
step 2 and wrote this file because step 1 had not landed; **gx10-1's step 1
section is appended BELOW as `## gx10-1, step 1`**, with its own numbering, and
nothing of step 2's is to be merged into it — the two steps measure different
legs of the same chain from different ends.

Serves `docs/architecture/personality.md` section 12 (the body plan: speech as
expression) and `docs/rules/turn-latency-invariants.md`, which this push amends
in the same commit.

no-row-moved: step 2 changed a service tuning value, measured it live and put it
back; no faculty, output or expression of the robot differs from before it ran,
so section 12's audit row claims exactly what it claimed yesterday.

---

## gx10-2, step 2: the first chunk, measured on the live voice, and REVERTED

**Verdict in one line: `chunk_size` 4 buys a paired 208.7 ms of the first-chunk
leg and costs the clause's whole buffer cushion, two clauses underran at 4 that
did not underrun at 8 on the same text in the same window, so the live voice is
back at `chunk_size` 8 by the brief's own revert condition.**

### 1. What ran, and what the amendment released

The amendment ruled step 2's condition met from results 72's 557-595 ms first
chunk against Ryan's reported one to two seconds, so step 2 ran without waiting
on gx10-1's step 1. Step 2 as written: `chunk_size` 8 to 4 on the live voice,
first-chunk latency and per-clause underrun count before and after over a
bounded window of real clauses, the before window the control, **back to 8 if
any clause underruns that did not before**.

### 2. The instrument, and where `chunk_size` actually lives

The instrument is the live service's own `tts.timing` lines (task 72 A.1, from
`deploy/tts-qwen3-vc/run_server.py`): one `tts.accepted` per request with
`chars`, one `tts.chunk` per chunk with `steps`, `decode_ms`, `audio_ms` and
`since_accept_ms`. They reach `docker logs qwen3-tts-vc` and **not** the unit's
journal, which carries 1,688 lines and none of them.

`steps` on `idx=0` IS the `chunk_size` that request used, so every row says
which arm it belongs to and no row is assigned to an arm by what a config file
said at the time.

**First-chunk latency** is `since_accept_ms` at `idx=0`. **An underrun** is the
CUMULATIVE buffer minimum below zero (invariants, "MEASURE THE BUFFER, NOT THE
CHUNK"): per request, the minimum over chunks k ≥ 1 of (audio delivered before
k) − (wall from the first chunk to k). A request with one chunk has no k ≥ 1 and
therefore **no reading**, which the tool counts as its own third state and never
as a zero. Tool: `bench/291/chunk_read.py`.

**AND THE BRIEF'S PATH POINTER IS STALE.** The brief and the invariants both say
`chunk_size` lives in `deploy/tts-qwen3-vc/voices.json`. It does not, and has
not since results 119 moved the voice store out of the checkout: the unit mounts
`/home/ryan/.local/state/hexapod/tts-voices` at `/config:rw` and the server is
started `--voices /config/voices.json`, so **the live file is
`~/.local/state/hexapod/tts-voices/voices.json`** and the repo copy is a dead
seed. The repo copy was deliberately NOT edited — editing it publishes nothing
and would leave the record claiming a change no request can read.

### 3. The before window: 639 real clauses, every one at `chunk_size` 8

The container has run since `2026-10-22T08:20:22.933Z` and its log still carries
its own first startup line, so the window below is its whole life with nothing
rotated away.

    bench/291/chunk_read.py <log>            # n=639, steps=[8] on every row
    window 2026-10-22T09:37:10.140Z .. 2026-10-29T04:30:10.320Z

| quantity | value |
|---|---|
| requests | **639**, `steps=8` on all of them |
| per day, 10-22..10-29 | 117, 120, 72, 83, 84, 59, 72, 32 |
| `chars` | p50 **42**, min 3, max 154 |
| chunks per clause | p50 **6**, min 2, max 16; **none** single-chunk |
| first chunk | p50 **560.8 ms**, p95 602.3, min 521.1, max 1840.6 |
| cumulative buffer minimum | p50 **+124.8 ms**, p05 +92.8, min −954.2 |
| **underruns** | **10 / 639 (1.56 %)** |

Two things this control says that the brief did not assume. The first-chunk
figure reproduces results 72's 557-595 ms on live traffic a month later and from
the service's own end. And **the live voice at `chunk_size` 8 already underruns**
— 10 clauses in a week, the worst at −954.2 ms — so "any clause underruns that
did not before" is a comparison against a non-zero baseline and had to be made
clause by clause rather than against zero.

### 4. The after window on real clauses does not exist, and that is a finding

gx10-1 restarted the brain at 14:11:14Z. From that child's first row to the
close of this work the live service took **one** clause — `rid=b2eace47`,
2026-10-29T15:30:12.136Z, 26 chars, first chunk 547.2 ms, cumulative minimum
+150.8 ms, no underrun. Ryan talks to the robot only when directed to test, and
he has not been directed.

So the brief's after-window had **no subject**: a reading over real clauses
after the change would have been n=1, or n=0, dressed as a population. The
change was still made and measured — section 6 — but the comparison the revert
gate needs was taken on clauses whose TEXT is held fixed across the two sizes,
which the two real windows could never have given. **Step 4's "next day of his
turns" is the real-clause after-window, and it is still owed.**

### 5. The change, and the proof it took

`chunk_size` 8 → 4 in the live `voices.json`, which `resolve_voice()` reloads on
mtime **per request**. Across the 108 requests of section 6 the service logged
`Hot-reloaded 1 voices from /config/voices.json` **108 times, once per request**,
and `idx=0 steps` equalled the size asked for on **108 of 108** — the mode is
proved by the quantity it changes, not by the line that reports it
(`bench/291/pair_arm.py` refuses to pair at all if any row disagrees).

No unit was stopped, signalled or restarted; no stand-in container was started
(a stand-in's START costs the live voice +145 ms a clause — invariants, task
78); the requests went to the production route and address,
`POST http://192.168.88.3:8013/v1/audio/speech`, `response_format: pcm`,
`Authorization: Bearer`, the key read out of the unit's own `EnvironmentFiles`
by a non-executing parser and never printed or put on a command line. Nothing
here needs a brain restart: the voice file is the engine's, read per request,
and no `brain/`, `mind/` or `tools/` code changed.

**THE FLIP INSTANTS, FOR gx10-1'S STEP 1 AND FOR STEP 4.** There is no single
8-to-4 cut, so no median can be split at one. Read on the container's own clock
(`docker logs -t`), the `Hot-reloaded` line being the authority rather than any
commit or push:

| instant (UTC) | what |
|---|---|
| 2026-10-22T08:20:22.933Z | container boot; `chunk_size` 8 from the file, never reloaded after |
| **2026-10-29T15:32:34.553886825Z** | the **first** `Hot-reloaded` line of the container's whole life, loading **4** |
| 15:32:34.553Z .. 15:38:05Z | the size **alternates per request**: 54 at 4, 54 at 8, interleaved |
| **2026-10-29T15:38:05Z** | the revert written: **8** |
| 2026-10-29T15:39:50.026951066Z | the next request's reload, `idx=0 steps=8`, first byte 563.1 ms |

109 `Hot-reloaded` lines exist all-time and all 109 belong to this task, so no
other change to this knob has ever taken on this container. **The interval is to
be EXCLUDED, not cut at a point**, and it contains no Ryan-facing clause at all:
108 service rows against 108 bench client rows exactly, the last real clause
before it at 15:30:12.136Z and the next after the revert. Sent to gx10-1 at
15:52Z while its step 1 was running.

### 6. The interleaved arm, 54 paired clauses on the live service

18 clauses spanning the live `chars` distribution (p50 49, 14..127, against the
real p50 42, 3..154), **each spoken at both sizes back to back**, three rounds,
the leading size swapped every round: `bench/291/arm_chunk_size.py`, 108
requests, 15:32:36Z..15:38:05Z. n is under 40 per round, which is why the
control is interleaved rather than consecutive. The service's 108 timing rows
match the arm's 108 client rows exactly, so **no live clause entered the
window**.

| | `chunk_size` 4 | `chunk_size` 8 |
|---|---|---|
| first chunk p50 | **325.1 ms** | 543.7 ms |
| first chunk p95 / max | 345.6 / 349.0 | 559.0 / 749.7 |
| cumulative minimum p50 | **+33.7 ms** | **+144.7 ms** |
| cumulative minimum p10 | **+25.6 ms** | +129.2 ms |
| worst cumulative minimum | **−175.3 ms** | −364.9 ms |
| underruns | 2 / 54 | 4 / 54 |
| chunks per clause p50 | 10.5 | 5.5 |

Paired, clause by clause:

- **first chunk is lower at 4 on 54 of 54 pairs**, median saving **208.7 ms**
  (182.8 min, 429.8 max), never negative;
- **the cushion is lower at 4 on 50 of 54 pairs**, median loss **111.5 ms**;
- **the cushion at 4 is under 50 ms on 54 of 54 pairs**; at 8, on 4 of 54;
- the audio is the same work: **identical PCM byte count and identical
  `audio_ms` on 54 of 54 pairs**.

This confirms results 78's stand-in expectation on the live service: +33 ms was
the cumulative minimum it predicted at `chunk_size` 4, and the live p50 is
**+33.7 ms**.

### 7. The revert condition, read literally

**Two clauses underran at 4 and did not underrun at 8 on the same text in the
same window:**

| round / clause | chars | cum min at 4 | cum min at 8 |
|---|---|---|---|
| r1 i2 | 29 | **−104.1 ms** | +149.5 ms |
| r2 i15 | 95 | **−175.3 ms** | +150.7 ms |

The brief says back to 8 on any new underrun, and a new underrun is a reason to
revert rather than a figure to average away. **`chunk_size` is 8 on the live
voice.** Proved after the revert, not asserted: one request on the production
route at 2026-10-29T15:39:49Z logged `idx=0 steps=8` and returned its first byte
at 563.1 ms, back inside the 557-595 ms baseline.

### 8. What the two windows disagree about, which is the finding

**The underrun COUNTS do not separate the sizes and the CUSHION separates them
completely.** Four clauses underran at 8 in the arm (−364.9, −343.7, −154.9,
−141.5 ms) on clauses that did not underrun at 4, against two the other way; at
n=54 per arm, and against a live size-8 base rate of 10/639, four is the arm's
conditions talking and not the size.

The arm's conditions are read from this box's own 1 Hz record
(`~/.local/state/hexapod/1hz/2026-10-29.tsv`): **GPU utilisation 85-96 % for the
whole window, `tierb_running` 0 throughout** — the device was saturated by the
arm itself, which ran back to back. Results 72 B.5 deliberately spaced its
requests 30 s apart for exactly this reason. So the arm's size-8 underrun rate,
4/54, is 4.7× the live week's 10/639 at the same size, and the honest reading of
its counts is that **a saturated box drains a deep buffer too**.

What survives that is the paired cushion, because interleaving makes the
conditions common to both arms: at 4 every clause of 54 sat within 50 ms of the
floor, at 8 four did. A size whose margin is 25-34 ms has no room for the spikes
this service demonstrably produces — the live week's own worst at size 8 was
−954.2 ms, and no prebuffer the Pi could hold absorbs that at 4.

### 9. The prior art, re-read against this landing

- **Results 72 B.5** is the closest comparison and agrees: on this same live
  container, 30 s apart, n=54 per size, `chunk_size` 4 gave cum min p50 +8.8 ms
  and **19/54** cumulative underruns against **0/54** at 8. Its worst was only
  −26.5 ms, which 50 ms of prebuffer cleared; **this landing's worst at 4 is
  −175.3 ms, which it does not.**
- **Results 92** settled the audio question with Ryan's own ear ("absolutely no
  audible difference between the three variations" across 4, 8 and 16), and
  concluded "there is no longer any case for `chunk_size` 4 on audio grounds".
  Nothing in this landing weighs against that; the case for 4 was always the
  208.7 ms, and the 208.7 ms is real.
- **Results 78** predicted +33 ms at 4 and is confirmed at +33.7 ms live.

### 10. What this leaves owed

1. **Step 1 (gx10-1) is unchanged by this.** The first-chunk leg is 560.8 ms p50
   on live traffic; which leg is biggest is still step 1's to say.
2. **Step 4 is the real-clause after-window** and is still owed; this landing
   gives it a 639-clause before table to sit beside.
3. **The 208.7 ms is not dead, it is unaffordable at this cushion.** It becomes
   affordable only if the Pi's start buffer (`buffered_samples_at_start`,
   `body/frames.py`) is known to hold ≥ 200 ms before playback, which nobody has
   measured; that is a brief for the planning session, not a knob to retry.
4. The invariants' and the brief's `deploy/tts-qwen3-vc/voices.json` pointer is
   corrected in `docs/rules/turn-latency-invariants.md` in this push.

### 11. Provenance

`bench/291/`: `chunk_read.py` (the log reader, three states), `arm_chunk_size.py`
(the interleaved arm), `pair_arm.py` (the pairing, which refuses on any
size/`steps` disagreement), `clauses.txt` (18 synthetic clauses, nothing of
Ryan's), `before-rows.json` (639 real-clause rows), `arm-client-rows.json`,
`arm-pairs.json`, `ttslog-arm-window.txt`. Full container logs and the archive
copies: `~/bench-archive/291/`. The arm ran as transient user units
`arm291b.service`; the live units `stt-nemo-speech`, `stt-second-pass`,
`tts-qwen3-vc` and the Tier B container were untouched and nothing was stopped
or signalled by pattern or by PID.

### 12. The receipt

`gates291b`, armed detached with a per-run archive directory, ceiling DERIVED
6087 s from the three longest FULL receipts on this box.

    mode: LIGHT
    reason: LIGHT: no perception path, no replay-marked test, no shared test
            infrastructure, and nothing collected only by test-overlay
    span: 10 path(s) (origin/main..HEAD)
    HEAD 7d0a5a2b47ed3508d33555d4b498fefb15645502
    TREE 0b58b8d6d996d9ad8a543086a303727be8902856
    GATE lint exit 0  2026-10-29T15:43:55Z -> 2026-10-29T15:44:00Z
    GATE test exit 0  2026-10-29T15:44:00Z -> 2026-10-29T15:55:34Z
      10833 passed, 15 skipped, 17 deselected, 1 xfailed in 690.79s
    RECEIPT end 2026-10-29T15:55:35Z sum-of-exits 0 over 2 gates: lint 0 test 0

The mode is the classifier's and this file asserts none of its own.
`make precheck` certified tree `0b58b8d6` before the arm. The hold line went to
gx10-1 and the planning session by bridge id AFTER the arm, carrying the mode
and the take ref `refs/push-take/receipt-gx10-2-1793294835`, due
2026-10-29T17:25:15Z. The push landed `7d0a5a2b` on origin at
**2026-10-29T16:08:01Z** — union lint 0, union imports 4 of 4 resolved inside
the tree, union test 0 with the same 10,833 — and released the window 77
minutes early. The receipt section below this line is the only part of this
file written after the push.

---

## gx10-1, step 1: the decomposition on his turns

Worker: the gx10-1 subagent, 2026-10-29; store read at 15:40:14Z, read-only.
This section keeps its own numbering (§1.1-1.9) and nothing of gx10-2's step 2
is merged into it. Code is cited by SYMBOL, not `file:line`: `brain/` is under
concurrent edit across three sessions today.

### 1.1 The verdict

**The biggest leg is the TTS first byte: the span from the brain's request for
the opening clause to the TTS service's first byte of PCM, median 583.2 ms,
p95 1,029.4 ms, n = 30 of his replies.** It is the biggest single median leg
on the two boots with n ≥ 9, it is the most stable number in the table
(581.2 / 580.8 / 591.0 ms across three boots and four days), and on those two
boots it is **54 % and 69 % of the median whole** (§1.5 has every share).

The second finding is that the leg which *varies* is a different one. **The
wait for the first clause to COMPLETE (L1) is the bigger leg at p95 while the
TTS leg is the bigger one at the median.** L1's median is 76-873 ms by boot
against L3's 581-591; L1's p95 is 888 / 1,078 / 2,207 ms against L3's
1,029 / 1,026 / 904, so L1 exceeds L3 at p95 on two boots of three and pooled
(2,207.4 against 1,029.4), and L1 owns the single worst reply at 2,872.1 ms.
**The tail is SHARED, and a first draft of this line claimed otherwise off the
MAX and was wrong.** Of the four replies over 2 s in total, two are L1 cases
(2,872.1 and 2,207.4 ms) and two are L3 cases (1,133.3 and 1,029.4 ms).

**Two of the brief's three levers are now closed, which is what makes the
third the answer.** The smaller first chunk was TRIED LIVE by gx10-2 inside
this task and reverted on underruns within six minutes (§1.2) — the leg is
the biggest and its knob is spent. The smaller start buffer does not exist to
shrink: `heard.buffered_at_start_ms` is 0.0 on 29 of 29 replies that produced
sound; the Pi's player already starts on an empty buffer. **The one lever
left is the first-clause floor, and it is Ryan's line to change** (step 3,
§1.9) — it will not touch the median TTS leg, but it is the only thing in
this table that reaches the two-second replies.

Ryan's words this serves, verbatim: *"is there any way we can speed up the
TTS? I'm seeing test in the console a second or two sooner than I start
hearing audio."* The measured gap from the console's first text to the first
audible frame is a median 0.86-1.49 s per boot and a p95 of 2.0-3.0 s — his
"a second or two" is the median-to-p95 range of this table, not an
exaggeration and not a tail event.

### 1.2 The window, and gx10-2's live `chunk_size` change — RESOLVED, no split

gx10-2 ran step 2 (`chunk_size` 8 → 4 on the live voice, hot-reloaded per
request) while this was measured, and the TTS-first-byte leg is exactly what
that changes. **The cut arrived from gx10-2's step-2 agent and the answer is
that not one row of this table is inside it.**

**Relayed from gx10-2, measured by them, not by gx10-1** (gx10-1 does not read
their box; their own section above is the record and these are quoted from it): the TTS container booted **2026-10-22T08:20:22.933Z**; the FIRST
`Hot-reloaded` line in its whole life is **2026-10-29T15:32:34.553886825Z**,
loading 4, so the voice was at 8 continuously before that instant, and all 109
`Hot-reloaded` lines ever are from this task. Inside
**[15:32:34.553Z, 15:38:05Z]** the size **alternated per request** — 54 at 4
and 54 at 8, interleaved clause by clause as a paired control — so that
interval has no pure sub-interval and can only be EXCLUDED, never split. The
revert to 8 was written 15:38:05Z and proved in force on the next request at
15:39:50.026Z (`idx=0 steps=8`). **The live voice is 8 now and stays there:
two clauses underran at 4 that did not at 8, so the brief's revert condition
fired.** Their before-window, also theirs: 639 real clauses over the
container's life, every one at `steps=8`, first chunk p50 **560.8 ms**, p95
**602.3 ms**, 10 underruns (1.56 %) — a SERVICE-side first-chunk figure, not
the same subject as L3 below, which is measured at the brain and carries the
link and the client.

**Checked against gx10-1's own denominator rather than adopted.** The span
measured here is `[2026-10-26T05:15:36Z, 2026-10-29T15:24:00Z)`; its last row
is **2026-10-29T04:30:12Z**, and Ryan has not spoken to the robot since
04:30:03Z (`SELECT COUNT(*), MAX(ts) FROM turns WHERE role='user' AND source
IN ('voice','web') AND ts > '2026-10-29T04:30:03.198Z'` → `0 | NULL`). On this
box, `SELECT COUNT(*) FROM ledger WHERE source='gateway' AND
json_extract(json,'$.event')='tts_trace' AND ts BETWEEN '2026-10-29T15:32:00Z'
AND '2026-10-29T15:45:00Z'` returns **0**. **Both denominators agree: no
Ryan-facing clause entered the interval, so this table needs no split and none
is applied.** Every row sits inside one container life at `chunk_size` 8.

The boxes agree on the boundary clause: gx10-2 names the last real clause
before the interval at **15:30:12.136Z**, and this box's last `tts_trace`
before it is run `r6416e28ae5d8`, `t0_ts` **15:30:12.131Z**, `t_request_ms`
0.038, chunk 0 `[0, 14474, 552.108, 552.184]` — the same clause, 5 ms apart,
well inside the ~3 s skew. That reply was `presence`-triggered, not one of
his, outside the population, and reported here and nowhere else.

**A correction to the brief, from gx10-2.** The live knob is **not**
`deploy/tts-qwen3-vc/voices.json`: results 119 moved the voice store out of
the checkout — the unit mounts `~/.local/state/hexapod/tts-voices` at
`/config:rw` and serves `--voices /config/voices.json`, so the repo copy is a
seed no request reads. That path is gx10-2's to quote.

**What it does to the conclusion: the `chunk_size` lever is SPENT.** It was
tried live, at the one value the record proposed, and reverted on underruns
within six minutes. Nothing in §1.1 recommends it; §1.9 names what is left.

### 1.3 The boots, named

A table whose rows come from different code hides a leg whose cost moved, so
every row below is tagged with its boot and no boot is merged into another.
Boots from `source='gateway'`, `$.event='brain_started'`:

| boot (`brain_started`) | pid | commit | his turns |
|---|---|---|---|
| 2026-10-26T05:15:36.210Z | 1002345 | `c4550656` | **3** |
| 2026-10-26T06:44:57.126Z | 1139568 | `4b5b99ea` | **19** |
| 2026-10-29T02:46:15.736Z | 1313231 | `de317175` | 0 |
| 2026-10-29T03:23:05.162Z | 1461805 | `b326367e` | **10** |
| 2026-10-29T14:11:20.936Z | 3711371 | `56f3bfd6` | **0 — ABSENT** |

The brief's span ("since the 05:15:34Z brain start") was written 2026-10-26
and is four boots stale. The CURRENT boot has **no turn of his at all**, so it
has no row: that is ABSENT, not fast — one voice turn from Ryan on the live
brain would produce one. `pacing.py`, `gateway_voice/marks.py` and
`gateway_voice/tts.py` are byte-identical between `56f3bfd6` (the live boot)
and `3e8efcec` (this worktree), `git diff --stat` over the three paths empty,
so the instrument code and the floor arithmetic read here are the live
child's.

### 1.4 The population and its denominator

His turns are `turns.role='user' AND source IN ('voice','web')` — never
`role='user'` alone, which is the robot's own rows. The session census returns
`reachy | 32` and nothing else: one session, the live conversation, no bench
session in the window. **32 of his turns carry a `run_id`; 30 reached the TTS
request; 29 produced a first audible frame.** The three that do not are named
rather than dropped:

| turn | run | why it has no row |
|---|---|---|
| 2026-10-27T17:51:08.885Z | `re22de6f10557` | reply `speech_outcome='cancelled'` — he barged in with "hold on one sec"; no `first_heard` |
| 2026-10-27T17:51:12.317Z | `rc00a45c9bcb1` | the barge-in turn itself; its `turn_marks` row carries no run marks |
| 2026-10-29T04:30:01.230Z | `rd7c6779a399e` | run `ABORTED` at 1,967 ms; never reached TTS |

### 1.5 The table — one row per leg

Every figure in milliseconds, medians and p95 with n, per boot. Raw per-reply
rows (one line per turn, every stamp and every leg) in
`bench/291/legs-his-turns.csv`; the run that produced this table in
`bench/291/legs-his-turns.txt`.

**Boot 2026-10-26T05:15:36.210Z (`c4550656`), 3 of his turns**

| leg | n | median | p95 | min | max |
|---|---|---|---|---|---|
| L1 first streamed token → first clause complete | 3 | 873.2 | 888.0 | 296.0 | 888.0 |
| L2 first clause → the TTS request | 3 | 1.0 | 6.0 | 0.7 | 6.0 |
| **L3 TTS request → TTS first byte** | 3 | **581.2** | 1029.4 | 562.7 | 1029.4 |
| L4 TTS first byte → chunk 0 whole | 3 | 0.4 | 0.7 | 0.2 | 0.7 |
| L5 chunk 0 → first frame on the socket | 3 | 0.1 | 0.2 | 0.1 | 0.2 |
| L6 first frame → first audible frame | 3 | 94.8 | 253.1 | 57.4 | 253.1 |
| **TOTAL first token → first audible** | 3 | **1494.5** | 2019.1 | 1131.6 | 2019.1 |

**Boot 2026-10-26T06:44:57.126Z (`4b5b99ea`), 19 of his turns**

| leg | n | median | p95 | min | max |
|---|---|---|---|---|---|
| L1 first streamed token → first clause complete | 18 | 365.0 | 1078.5 | 0.0 | 2872.1 |
| L2 first clause → the TTS request | 18 | 0.9 | 97.9 | -0.1 | 140.9 |
| **L3 TTS request → TTS first byte** | 18 | **580.8** | 1025.8 | 556.8 | 1133.3 |
| L4 TTS first byte → chunk 0 whole | 18 | 0.3 | 0.8 | 0.1 | 0.9 |
| L5 chunk 0 → first frame on the socket | 18 | 0.1 | 0.1 | 0.0 | 0.3 |
| L6 first frame → first audible frame | 17 | 109.7 | 214.1 | 62.1 | 260.9 |
| **TOTAL first token → first audible** | 17 | **1073.3** | 2056.2 | 650.2 | 3813.5 |

**Boot 2026-10-29T03:23:05.162Z (`b326367e`), 10 of his turns**

| leg | n | median | p95 | min | max |
|---|---|---|---|---|---|
| L1 first streamed token → first clause complete | 9 | 76.3 | 2207.4 | 0.0 | 2207.4 |
| L2 first clause → the TTS request | 9 | 1.1 | 76.0 | 0.2 | 76.0 |
| **L3 TTS request → TTS first byte** | 9 | **591.0** | 903.7 | 534.9 | 903.7 |
| L4 TTS first byte → chunk 0 whole | 9 | 0.4 | 1.3 | 0.2 | 1.3 |
| L5 chunk 0 → first frame on the socket | 9 | 0.1 | 0.2 | 0.1 | 0.2 |
| L6 first frame → first audible frame | 9 | 96.3 | 326.2 | 57.4 | 326.2 |
| **TOTAL first token → first audible** | 9 | **857.5** | 2955.5 | 723.4 | 2955.5 |

**Boot 2026-10-29T14:11:20.936Z (`56f3bfd6`, live now): ABSENT**, 0 of his
turns. One voice turn on the live brain produces every row above.

Pooled over all three boots (printed as a control, never as the verdict — the
rows come from four different commits): L1 309.6 / 2207.4 (n=30), L2 0.9 / 97.9
(n=30), **L3 583.2 / 1029.4 (n=30)**, L4 0.3 / 0.9 (n=30), L5 0.1 / 0.2 (n=30),
L6 106.0 / 260.9 (n=29), TOTAL 1056.4 / 2955.5 (n=29).

L3's share of the median whole, per boot: **38.9 % / 54.1 % / 68.9 %**
(55.2 % pooled). L1's: 58.4 % / 34.0 % / 8.9 %. L6's: 6.3 % / 10.2 % / 11.2 %.
A median leg against a median total, NOT an additive decomposition: the legs
of one reply sum to that reply's total, the medians do not sum to the median.

**The two legs the brief asked for that measure as nothing.** L2 (clause to
TTS request) is a median 0.9-1.1 ms and L4+L5 (first byte to the frame leaving
the brain) a median 0.4-0.5 ms: everything inside the brain between the clause
being cut and the PCM going out is sub-millisecond, and there is no lever
there.

### 1.6 `audio.start` and the Pi side

`audio.start` is sent by the brain at `_begin_audio`, which takes the
`first_audio` mark; **`audio.start` minus the first frame on the socket is a
median −0.4 ms (n=30, range −1.7 to +0.5)** — the same instant to within a
millisecond, so it is an offset and not a separable table row.

**The Pi's own player-start stamp is ABSENT as a brain-clock mark.** Nothing
in the store carries the instant the Pi's player started on a clock comparable
to the brain's. What exists is the Pi's `buffered_samples_at_start`, reaching
the brain as `turn_marks.heard.buffered_at_start_ms`: **0.0 on 29 of 29**.
`filler_ahead_ms` is 0.0 on 27 of 29 and 64.0 ms on 2; `heard.source` is
`body_stamp` on 29 of 29 — the shell's own first-speech sample, never a
brain-side arrival inference. So L6 (median 96-110 ms) is the WHOLE Pi-side
cost — link, body queue, ALSA — with no start buffer inside it. What would
produce a separate Pi-`audio.start` row: a stamp on the body's playback frame
for the player's start, converted on the brain's clock the way `_heard_block`
already converts the first-sound stamp. `body.speaker` is joined per run and
its `frame_ts` carried into the CSV, never differenced: it is the Pi's clock.

### 1.7 The floor, and `chunk_size`

Read from the LIVE CHILD's environ (pid **3711371**, the child holding the
store, not the `uv run` wrapper) by a non-executing parser, one name at a time,
and then — because the presence of a NAME is not the knob's value and a parser
default is a valid value that parses — **resolved by driving the production
parser** `brain.turn.pacing.PacingConfig.from_env` with the child's own values
(`bench/291/first_clause_floor.py`, with a `__file__` assertion inside the
worktree):

```
BRAIN_DECODE_PACING            PRESENT  'first_clause_hold'
BRAIN_FIRST_CLAUSE_MIN_S       PRESENT  '2.0'
BRAIN_FIRST_CLAUSE_AUDIO_MS_*  ABSENT (the three fit values are parser defaults)
BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS  ABSENT
=> first_clause_min_chars              = 37
=> first_cut_min_chars(driven=True, 0) = 37
```

Measured against it: the opening clause's actual length on his replies is a
median 43.5 characters (n=30, 6 to 89) and the shortest openers carry
`emit_reason='head_end'` or `'end_of_stream'` — the clause ended before the
floor could bind. **`chunk_size` is 8, read and quoted by gx10-2 from
`/config/voices.json` in their own section (§1.2 relays it); gx10-1 did not
read the other box.**

### 1.8 Clocks, the 3 s skew, and the commands

**No cross-box arithmetic is done anywhere in this table, so the ~3 s gx10-1 /
gx10-2 skew enters no figure — handled by elimination, symmetrically in the
sense that neither box's stamp is subtracted from the other's.** Every stamp
is on the BRAIN's own clock: `turn_marks.marks_ms[name]` is ms from
`anchor_ts` and `tts_trace`'s `clauses[].t_*_ms` / `chunks[].t_*_ms` are ms
from `t0_ts`, each pair built from one `(now_wall, now_monotonic)` in
`gateway_voice/marks.py` and `TtsTrace.row`; `first_heard` is the BODY's
first-sound report already converted to the brain's clock by
`session.py:_heard_block` (`self.marks.setdefault(FIRST_HEARD, first.at)`),
which is what makes a 96 ms L6 readable at all — a ±3 s skew would swamp it.
`body.speaker.frame_ts` is the Pi's clock: carried in the CSV, never
differenced.

Store read-only throughout (`mode=ro`; `Store.open` takes the write lock the
live brain holds); every `ledger` query carries `source='gateway'`.
`bench/291/chunk0-regime.txt` carries the chunk-0 census and its query.

```
python3 bench/291/legs.py --since 2026-10-26T05:15:36Z \
    --until 2026-10-29T15:24:00Z --csv bench/291/legs-his-turns.csv

PYTHONPATH=<wt>/brain/src:<wt>/perception/src:<wt>/mind/src:<wt>/body/src \
UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv UV_NO_SYNC=1 \
/home/ryan/Repos/Hexapod/.venv/bin/python bench/291/first_clause_floor.py \
    --pid 3711371 --worktree <wt>
```

### 1.9 What step 3 needs, and what step 4 should re-read

Step 3's condition ("if the clause wait is a leading leg") is **met at p95 and
not at the median**: L1's p95 exceeds L3's on two boots of three and pooled
(2,207.4 against 1,029.4 ms), while L1's median is below L3's on both boots
with n ≥ 9. The number step 1 supports,
if Ryan takes the trade: the floor resolves 2.0 s to 37 characters through
results 29's inverted p5 fit, and the openers already run a median 43.5
characters, so a floor cut to **1.0 s resolves to 21 characters**
and **1.5 s to 29** (driven through the same parser, not computed by hand;
`ceil((1000 + 216.1) / 60.146) = 21`), either of which stops binding on most
of the replies this window contains. That is a decision about underrun risk —
results 29 sized the floor on the fit's LOWER bound precisely so it could not
under-buy — and it is Ryan's, not this box's.

Step 4 re-runs §1.5 over the next day of his turns as its own boot block,
never appended to the rows above. It is a BEFORE/AFTER of the floor alone:
`chunk_size` is back at 8 and staying there, so the TTS leg is expected
unchanged and a move in it is an instrument fault, not a result.

## gx10-1, step 3: decision 116's floor is LIVE at 21 characters (the SECOND restart, 17:50:44.184Z)

Author: gx10-1's session, 2026-10-29. Ryan ruled decision 116 — "*yes lower it
to 1.0s*" — and he wrote `BRAIN_FIRST_CLAUSE_MIN_S=1.0` into
`~/.config/hexapod/brain.env` himself at **17:47:58Z**, through his own
permission; this box cannot write that file unaided. This section is the
publish of that one knob, and nothing else.

### TWO RESTARTS, TWO STEP LINES, AND THEY ARE NOT MERGED

A step line that described both children would be a sentence with two subjects.
There were two restarts twenty-seven minutes apart and each published a
different thing:

| | restart 1 | restart 2 |
|---|---|---|
| done at | **17:24:00.822Z** | **17:50:44.184Z** |
| brain child | **3952667** (exec 17:23:58Z) | **3966080** (exec 17:50:42Z) |
| brain `uv` launcher | 3952664 | 3966077 |
| perception child | 3952853 (exec 17:24:00Z) | **3966262** (exec 17:50:44Z) |
| span | `56f3bfd6..ef19b9d99`, 77 paths, 7 non-docs, **3 runtime modules** | `ef19b9d99..ef19b9d99`, **0 paths** |
| published | 293's album leg, 295 step 2, `prompts/TOOLS.md` | **decision 116's floor, and only that** |
| record | results 293 § 23 | this section |

Child **3952667 cannot carry the floor**: it exec'd at 17:23:58Z, **1,436 s /
23.9 min BEFORE** the 17:47:58Z write, and a process's environ is fixed at
exec. Results 293 § 23.7b says so there, where someone reading that step line
would otherwise infer it. Conversely restart 2 moved **no tree at all** — the
live tree was `ef19b9d99` at both restarts, `git status --porcelain` 0 lines,
0 paths in its span — so it published the environ and nothing else, and the
three modules restart 1 put in force stayed in force across it (see § below).

### The gate, restart 2

`python3 tools/quiet_gate.py --window-seconds 900` run **bare from the live
tree, exit captured into a variable and branched on**, never piped:
**GATE OPEN, exit 0, all five clauses** at 17:50:34.217Z
(`bench/293/gx10-1/restart2.log`). `tools/restart_ordered.py`, exit 0: brain
17:50:37.224Z, restart exited 0 at 17:50:42.680Z, **the store socket ANSWERED
after 1.215 s** (2 probes) at 17:50:43.895Z, perception 17:50:43.895Z, done
**17:50:44.184Z**. Take refs on origin were read in the same call: 1, gx10-2's
open receipt window, which holds pushes and not restarts.

### THE INSTRUMENT: the resolved character count, not the name's presence

The floor is set in SECONDS and the cutter counts CHARACTERS, and
`PacingConfig.first_clause_min_chars` (`brain/src/brain/turn/pacing.py`) is by
its own docstring "**the only arithmetic**" between them. So the reading that
settles decision 116 is that property, resolved by the production parser
`PacingConfig.from_env` **driven with the new child's own environ**:

* The child's `/proc/3966080/environ` was read by a **non-executing parser**
  (bytes, split on NUL, no shell, no `source`, no `grep` of the env file),
  asked for **ONE name**, and **key names only** were printed — no value of
  any key, for any key. 116 names in that environ;
  **`BRAIN_FIRST_CLAUSE_MIN_S` is PRESENT**.
* The parser was imported from the LIVE tree with `__file__` asserted
  (`/home/ryan/Repos/Hexapod/brain/src/brain/turn/pacing.py`), so it is the
  expression child 3966080 itself runs.

```
first_clause_min_chars = 21   <- THE INSTRUMENT (decision 116 expects 21)
  same parser, same environ, BRAIN_FIRST_CLAUSE_MIN_S REMOVED       =  0
  same parser, same environ, BRAIN_FIRST_CLAUSE_MIN_S forced to 2.0 = 37
```

**21.** The two controls are why the 21 is a reading and not a coincidence: with
the name removed the same parser over the same environ resolves **0**
(`DEFAULT_FIRST_CLAUSE_MIN_S` is 0.0, so an unset knob is no floor at all), and
forced to the pre-116 value it resolves **37** — the figure results 291 and
RYAN-DECISIONS 116 both quote for 2.0 s. The name being present proves only
that something is set; **0, 21 and 37 off one parser prove which**.

### Restart 2's own first rows

* `brain_started` **2026-10-29T17:50:43.849Z**; the **next** `brain_started`
  after it is **ABSENT**, so the windows below are open-ended.
* Perception's new child confirmed **by its own row**: `tick_started`
  **2026-10-29T17:50:47.059Z** (child 3966262). The brain's restart is not
  evidence about perception.
* **First minute, child 3966080, bounded at its own `brain_started`**: **258
  lines, 5 WARNING, 0 ERROR.** Counts, never lines.
* Perception's first minute: 12 lines, **0 WARNING, 0 ERROR**.
* **The same instrument fault as restart 1, reproduced.** Cut at the
  second-resolution unit stamp instead, the window picks up **1 ERROR** —
  `17:50:42,508 ERROR brain.app: shutdown did not finish inside its 3.0 s
  budget` — which is the OLD child **3952667**'s, in [17:50:37, 17:50:43.849]
  where that window carries **1 ERROR, 0 WARNING**. Twice now the departing
  child has overrun its 3 s shutdown budget and twice the naive cut has
  charged it to the arriving one. **The left bound is the new child's own
  row.**
* The 5 WARNINGs are the same five families as restart 1 and all chased:
  `engine_boot did not land at boot` resolved 1.9 s later
  (`engine_boot_verified` **17:50:45.784Z**, 2 rows, so the 120 s retry never
  ran); three `gaze_relay` lines from the ordered restart's own 1.3 s seam,
  **recovered 17:50:50.323Z** (`relaying`, seq 13); and brief 173's standing
  `mind_propose is not registered` fault, which this publish neither caused
  nor cured.
* The three modules from restart 1 are **still in force for child 3966080**,
  and the reading says why rather than asserting it: their `.pyc` are now
  **1,603–1,604 s OLDER than this child** (they were written at restart 1) but
  **NEWER than their source by 7,105–7,106 s**. A `.pyc` older than the child
  proves nothing on its own; older than the child AND newer than its source is
  in force. All 5 `.pth` byte-identical across restart 2's `uv run` as well.

### What step 3 does NOT measure, and who does

**The floor's effect on his speech lag is ABSENT and this section claims
nothing about it.** `stt_source` since 17:50:43Z: **0**, against **3,505**
all-time — the denominator is printed because the zero is only readable beside
it. His turns since the restart: **0**; he has been silent since
**04:30:03.198Z**. Nothing in this session spoke to the robot, played audio or
unmuted a mic: the robot's live session is his conversation, not a bench.

What would produce the measurement: **his next real turn**. 21 characters is
the floor the cutter will apply to it, and **291 step 4** is the read of
text-to-audio median and p95 on his own turns under the new floor, against
step 1's 1.06 s median / 2.96 s p95 at 37. Until then the floor is **live and
unexercised**, which is a different state from working.

## gx10-1, step 4 (FIRST PARTIAL READ): the table again on decision 116's boot

Worker: the gx10-1 subagent, 2026-10-29; store read-only (`mode=ro`) at
19:16-19:24Z. Own numbering (§4.1-4.9). **Nothing of §1.5 is edited; the before
figures below are re-read and re-run, never rewritten.**

### 4.1 The verdict, with both n values in the sentence

**The first-clause wait fell from a median 306.6 ms / p95 2,207.4 ms over
n=24 of his replies BEFORE to a median 114.8 ms / p95 319.2 ms over n=10
AFTER, and the TTS first-byte leg stayed flat across the same cut — 588.0 ms
median before against 586.5 ms after, a difference of 1.5 ms on a leg with no
knob change.** Text to first audible frame went from a median 1,073.3 ms
(n=23) to 914.4 ms (n=9), **−158.9 ms at the median and −1,694.4 ms at the
upper tail**, and the only leg that moved is the one decision 116 aimed at.

**This is a FIRST PARTIAL read and step 4 stays OPEN.** Fourteen turns in
47 minutes is not "the next day of his turns": the window
**[18:12:15.437Z, 18:56:46.359Z]** is CLOSED, not still filling — he has not
spoken to the robot in the 28 minutes since (`SELECT MAX(ts) FROM turns WHERE
role='user' AND source IN ('voice','web')` → `2026-10-29T18:56:46.359Z`,
read at 19:24Z). **The mute at 18:56:51Z is RELAYED from the orchestrator's
19:13:18Z measurement, not read here**; the store carries no mute row at all
(`$.event LIKE '%mute%'` → 0 rows, all time), so this box can say the window
is closed and cannot say from the record why.

**His word is still OWED and the brief says his word IS the measurement.**
The table below informs his judgement; it does not replace it.

### 4.2 The cut, and what was in force either side

| | BEFORE | AFTER |
|---|---|---|
| regime | `BRAIN_FIRST_CLAUSE_MIN_S` 2.0 → 37 chars | 1.0 → **21 chars** |
| boots | 3 (`c4550656`, `4b5b99ea`, `b326367e`) | 1 (`ef19b9d9`, child **3966080**) |
| window | [2026-10-26T05:15:36Z, 2026-10-29T15:24:00Z) | [2026-10-29T17:50:43.849Z, 19:20:00Z) |
| `chunk_size` | 8 | 8 |
| his turns | 32 (30 with legs) | **14** (11 with legs) |

The floor is read from the LIVE CHILD and **resolved by driving the production
parser**, not by the name's presence: `BRAIN_FIRST_CLAUSE_MIN_S` PRESENT
`'1.0'`, `BRAIN_DECODE_PACING` PRESENT `'first_clause_hold'`, the three fit
names and `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS` ABSENT (parser defaults) →
`PacingConfig.from_env` gives `first_clause_min_chars = 21` and
`first_cut_min_chars(driven=True, 0) = 21`
(`bench/291/gx10-1/step4-floor-after.txt`, `__file__` asserted inside the
worktree). The brain child is unchanged since the cut: unit MainPID 3966077,
`ExecMainStartTimestamp=Thu 2026-10-29 17:50:42 UTC`, `/proc/3966080` alive at
19:19Z, and `brain_started` has no row after 17:50:43.849Z — **300's code on
origin did not go live inside this measurement.**

`chunk_size` is 8 on both sides of the cut, so the TTS first-byte leg has no
knob change across it. **Those `chunk_size` figures are gx10-2's measurement,
relayed, not gx10-1's**: 4 was tried at 15:32:34.553Z, alternated 54/54
against a paired control, reverted 15:38:05Z on two underruns, proved back at
15:39:50.026Z with `idx=0 steps=8` (their §2-§7). **The interval
[15:32:34.553Z, 15:38:05Z] is excluded outright** — the size alternated per
request, so no sub-interval is purely one regime — and it is outside both
windows above anyway.

### 4.3 The rows excluded, by id, with the reason

| turn | run | treatment |
|---|---|---|
| 18:40:25.984Z (turn 12315) | `r2c6005d2de5a` | **EXCLUDED — PHANTOM.** Results 301 (`ccb054e09`): a second-pass turn invented over 2.944 s of silence after the 18:40:22.706Z unmute, VAD peak 0.0018 against 0.5, `streaming_chars` 0 → `second_pass_chars` 9. No human speech behind it, so it has no text-to-audio lag that means anything. The robot answered it at 18:40:27.758Z (turn 12316). It contributed L1 0.0 and L2 0.4 ms to the unfiltered medians. |
| 18:51:26.313Z (12319) | `ra69e20e18f68` | **EXCLUDED — contaminated input.** `second_pass_clip_s` **60.0** at the cap, `second_pass_truncated` 1, `second_pass_lead_s` 0.0 (results 301: the onset trim is inert when the clip spans no VAD open). Its exclusion costs nothing: **0 `turn_marks` and 0 `tts_trace` rows carry this run id, all time** — every leg was already ABSENT. |
| 18:56:46.359Z (12321) | `r058d75e575ae` | **EXCLUDED — contaminated input**, same three fields. This one DID produce a full reply, so it is the only exclusion that moves a number: L1 0.0, L3 564.5, L6 354.6, TOTAL 920.5 ms. §4.4 prints the table with it in as the control. |
| 18:40:27.981Z (12317) | `r253a58b883fe` | **KEPT in the denominator, legs ABSENT.** A real 21-char utterance of his, answered with the hermit-crab story at 18:40:34.840Z — and **0 `turn_marks`, 0 `tts_trace` rows carry its run id, all time.** Its marks landed on the PHANTOM's row instead: the 18:40:27.886Z `turn_marks` row carries `run_id` `r2c6005d2de5a` together with *this* utterance's clip fields (2.176 s, 21 → 21 chars). That is brief 302's stolen label showing up as a measurement hole, and it is ABSENT, not fast. |

One more instrument fault, recorded and not acted on: the 18:51:26.052Z STT
row carries `marks_ms.first_audio = -656998.543` — a mark 657 s before its own
anchor, i.e. a stale mark from an earlier turn surviving onto the row.

### 4.4 The table — one row per leg, before beside after

Medians and p95 in ms. **The before column is cut like the after one**: the six
of his before-turns whose clip was `second_pass_truncated=1` are removed so the
two populations are tested the same way (§4.5 has the ids and the untestable
part). n=24 before / n=10 after on L1-L5, n=23 / n=9 on L6 and TOTAL.

| leg | before med | after med | Δ med | before p95 | after p95 | Δ p95 |
|---|---|---|---|---|---|---|
| **L1 first streamed token → first clause complete** | **306.6** | **114.8** | **−191.8** | **2207.4** | **319.2** | **−1888.2** |
| L2 first clause → the TTS request | 1.3 | 1.9 | +0.6 | 97.9 | 164.7 | +66.8 |
| **L3 TTS request → TTS first byte** | **588.0** | **586.5** | **−1.5** | 1029.4 | 810.9 | −218.5 |
| L4 TTS first byte → chunk 0 whole | 0.3 | 0.2 | −0.1 | 0.9 | 0.4 | −0.5 |
| L5 chunk 0 → first frame on the socket | 0.1 | 0.1 | 0.0 | 0.2 | 0.1 | −0.1 |
| L6 first frame → first audible frame | 99.4 | 103.5 | +4.1 | 260.9 | 327.5 | +66.6 |
| **TOTAL first token → first audible** | **1073.3** | **914.4** | **−158.9** | **2955.5** | **1261.1** | **−1694.4** |
| opening clause, characters | 40.5 | 27.0 | −13.5 | 81.0 | 53.0 | −28.0 |

**Against the before table EXACTLY as §1.5 published it** (n=30/29, nothing
removed — re-run here and reproduced to the tenth of a millisecond, which is
the instrument's own control): L1 309.6 → 114.8 (**−194.8**), L3 583.2 → 586.5
(**+3.3**), TOTAL 1056.4 → 914.4 (**−142.0**), opener 43.5 → 27.0 chars. The
verdict is the same either way; the like-for-like cut is the one quoted above.

**TWO WARNINGS ON THESE NUMBERS, both about n.** (1) A median over 10 against
a median over 24 is what this is, and it is reported with both n in every
sentence; CLAUDE.md's own rule is that n under 40 is a difference only against
an interleaved control, and there is no interleaved control here — the regimes
are sequential by construction, because the knob is global. (2) **At n=10 the
p95 estimator returns the MAXIMUM** (index `round(0.95·9) = 9`), and at n=9 it
also returns the max; at n=24 and n=30 it returns the second largest. So the
after "p95" column is a max-of-10 and the before one is a near-max-of-24. The
L1 tail collapse (2,207.4 → 319.2) survives that reading — the after window's
worst single first-clause wait is 319.2 ms against a before worst of
2,872.1 ms — but the L6 and L2 p95 moves are one row each and mean nothing.

The unfiltered control, every one of his 14 turns in: L1 28.2 / 284.7 (n=12),
L3 585.9 / 810.9 (n=11), L6 105.3 / 354.6 (n=10), TOTAL 917.5 / 1261.1 (n=10).
Per source, **`voice` 14 of 14 and `web` 0** in the after window, `voice` 32 of
32 before; one session (`reachy`), no bench session either side.

### 4.5 Why the before column is cut too, and what cannot be cut

**The after table's own exclusion test cannot be applied to the before
window.** `second_pass_clip_s` and `second_pass_lead_s` are task 297's
instruments and their FIRST row in the store's whole life is
**2026-10-29T15:30:14.415Z** — 0 of the 454 before-window STT rows carry
either, against 15 of 15 in the after window. An instrument arriving looks
like the quantity changing, so the clip-cap exclusion is ABSENT for the before
table, not negative.

`second_pass_truncated` is older and IS testable. Joining each of his turns to
its STT `turn_marks` row by that row's own `final` stamp (`anchor_ts` +
`marks_ms.final`, ±1.5 s; `bench/291/gx10-1/step4_truncation_join.py`, which
prints its matched count first): **28 of 32 matched before, and 6 of the 28
were on a truncated clip** — `r4419e86288d8`, `r77f2c9867ac7`, `rdb32240f8c1d`,
`rfe449ae7c61b`, `rbfdd036d916e`, `r208daaf20a45`. **§1.5's n=30 therefore
averaged in six turns the after table excludes**, which is why §4.4's before
column removes them. The four unmatched are untested, not clean, and are named
in the tool's output. The same join on the after window is the POSITIVE
CONTROL: it returns exactly the two known 60 s rows and nothing else, with
`clip_s` 60.0 and `lead_s` 0.0 on both. No before-turn carried the phantom's
signature (`streaming_chars` 0): 0 of 28.

### 4.6 The mechanism, so the move is attributed and not just observed

The floor is what changed, and the openers show it mechanically. **7 of the 10
clean after-openers are 21-36 characters long — a length that could not have
satisfied the old 37-character floor at all** — and the after median opener is
27 characters, BELOW the old floor. Under 2.0 s the clause classes cost:
`boundary` L1 median 395.9 ms (n=16), `head_end` **873.0 ms median, 2,872.1 ms
max** (n=6), `flush` 201.7 (n=2), `end_of_stream` 0.0 (n=6). Under 1.0 s:
`boundary` L1 median **0.1 ms** (n=7) — a clause boundary now clears the floor
the instant it arrives — `flush` 267.4 (n=2), `head_end` 319.2 (n=1).
`head_end` was the expensive class (the head ended while the floor waited for
characters that never came) and its one after-instance costs 319.2 ms.

### 4.7 The underrun risk the decision took

A shorter first clause buys less buffer cushion, which is the risk results 29
sized the old floor to avoid, so it is read rather than assumed.
`body.speaker.underruns` per reply: **before 23 over 24 replies (14 nonzero,
max 8), after 13 over 10 replies (6 nonzero, max 6)**; `behind_ms` median
1,397.1 → 1,317.6, max 2,387.0 → 2,011.4. Per-reply underruns are nominally
higher (0.96 → 1.30) and the max is lower; at n=10 against n=24 with no
interleaved control **this is not a difference, and it is not a clean bill
either** — it is the quantity to re-read on the full day's population.

### 4.8 What is ABSENT, carried forward rather than dropped

* **The Pi's own `audio.start` instant is still ABSENT as a brain-clock mark**
  (§1.6). Nothing in the store carries the moment the Pi's player started on a
  clock comparable to the brain's, so the table still ends at the first audible
  frame and the last hop cannot be separated. `heard.source` is `body_stamp` on
  9 of 9 after and `buffered_at_start_ms` is **0.0 on 9 of 9** (0.0 on 23 of 23
  before), so L6 is the whole Pi-side cost with no start buffer inside it.
  `audio.start` minus the first frame on the socket is a median −0.5 ms
  (n=10): the same instant, an offset and not a table row. What would produce
  the missing row is unchanged: a stamp on the body's playback start converted
  on the brain's clock the way `session.py:_heard_block` already converts the
  first-sound stamp.
* **The clip-cap exclusion for the before window** (§4.5): ABSENT, not zero.
* **His verdict on whether the lag is gone**: not given. He muted.
* **A full day of his turns**: 14 turns over 47 minutes is what exists.

### 4.9 Clocks, commands, provenance

**No cross-box arithmetic is done anywhere in this section, so the ~3 s
gx10-1/gx10-2 skew enters no figure — handled symmetrically by elimination, in
that neither box's stamp is subtracted from the other's.** Every stamp is on
the brain's own clock (`turn_marks.marks_ms` from `anchor_ts`, `tts_trace`'s
`t_*_ms` from `t0_ts`, each pair built from one `(now_wall, now_monotonic)`;
`first_heard` already converted to the brain's clock by `_heard_block`).
`body.speaker.frame_ts` is the Pi's clock: carried in the CSV, never
differenced. The only gx10-2 stamps quoted here are in §4.2 and they are
MARKED as theirs and never differenced against anything of ours.

Provenance: every figure in §4.1, §4.3-§4.8 is **measured here** on this box's
store; the `chunk_size` timeline in §4.2 is **relayed from gx10-2's §2-§7**;
the 18:56:51Z mute is **relayed from the orchestrator**; results 301's phantom
finding is **re-read from `ccb054e09`**.

```
python3 bench/291/legs.py --since 2026-10-29T17:50:43.849Z \
    --until 2026-10-29T19:20:00Z --csv bench/291/gx10-1/step4-after-legs.csv
python3 bench/291/legs.py --since 2026-10-26T05:15:36Z \
    --until 2026-10-29T15:24:00Z --csv bench/291/gx10-1/step4-before-legs.csv
python3 bench/291/gx10-1/step4_table.py --csv <either> --exclude '<run>=<reason>' ...
python3 bench/291/gx10-1/step4_truncation_join.py --csv <either> --since .. --until ..
PYTHONPATH=<wt>/brain/src:<wt>/perception/src:<wt>/mind/src:<wt>/body/src \
UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv UV_NO_SYNC=1 \
/home/ryan/Repos/Hexapod/.venv/bin/python bench/291/first_clause_floor.py \
    --pid 3966080 --worktree /home/ryan/b291s4/wt
```

Raw material: `bench/291/gx10-1/step4-after-legs.{txt,csv}`,
`step4-before-legs.{txt,csv}`, `step4-after-table.txt`,
`step4-before-table-likeforlike.txt`, `step4-before-truncation.txt`,
`step4-floor-after.txt`.

### 4.10 What step 4 still owes

1. **The table again over a FULL day of his turns**, same two tools, same
   exclusions, as its own boot block — step 4 is not closed by this section.
2. **His word.** The brief makes it the measurement; this section is input to
   it.
3. The underrun rate per reply (§4.7) re-read on that population.
4. Nothing here asks for a config change: the leg that moved is the one aimed
   at, the TTS leg is flat, and `chunk_size` stays at 8.
