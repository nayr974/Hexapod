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
