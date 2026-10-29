# 304 results: the speech engine's first chunk, on its own box

**Serves `docs/architecture/personality.md` section 12 (the body plan: speech as
expression).** Box: gx10-2. Brief: `docs/tasks/304-the-first-chunk-on-its-own-box.md`.
Worked 2026-10-29 21:00-21:4xZ by the gx10-2 worker's subagent. Third person.
Raw material under `bench/304/`.

**Verdict in one line: step 1 GATES and it closed the gate.** `chunk_size` is a
per-call constant in the vendored engine, so the ramp is UNREACHABLE as a flag,
step 2 did not run, and step 4 is doubly not-run (gated off step 2, and held on
Ryan's live conversation besides). Step 3 ran and is reported in full.

## 1. Can the engine ramp? No: `chunk_size` is a per-call constant

### 1.1 What was read (the subject, established before the reading)

The running service is the container `qwen3-tts-vc`, started
**2026-10-22T08:20:22.933Z**, from image `faster-qwen3-tts-dgx-spark:local-u026`
= `sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16`,
which is byte-for-byte the id the unit's ExecStartPre refuses to start without.
The engine source was taken OUT of that image read-only by
`docker create` / `docker cp` / (container left stopped, removed at close) --
never `docker exec`, and nothing under `~/Repos` was touched. Two files carry
`chunk_size`:

| path in the image | sha256 | git blob |
|---|---|---|
| `/app/faster_qwen3_tts/model.py` | `8447b40d9ae9...c8c7f3` | `0e2e675f1dbf068b434d278a1078327ffd2c5fea` |
| `/app/faster_qwen3_tts/streaming.py` | `39a1420626c4...959010` | `5097c4b4d3b1f54d6e09c9214577e46a65a2fa1c` |
| `/app/examples/openai_server.py` | `92f9208138d4...f9a8ae` | `05151cebdf3269a32623ae7cf8ad3830d241cbf9` |

`model.py`'s blob `0e2e675f1dbf` is **identical to the repo's
`deploy/tts-standin/model_orig.py`**, which is therefore a faithful copy of the
live engine and not a stale one. That was checked rather than assumed, because
the whole of step 1 is a reading of a vendored file and a reading of the wrong
copy would have been invisible.

### 1.2 The reading, by AST walk

`bench/304/` carries the two walkers. The walk, not a grep, because a grep over
this question answers a different one (it cannot tell a Store from a Load, and
it cannot see a rebinding through a kwargs dict).

`generate_voice_clone_streaming` (`model.py`, symbol cited rather than
`file:line` -- the file is a vendored blob): `chunk_size: int = 12`, a plain
positional-or-keyword parameter. In the whole file the AST walk finds **zero
writers** of the name -- no `Assign`, `AugAssign`, `AnnAssign`, `For` target,
walrus, comprehension target or `with ... as`. It is read exactly twice: once as
`min_calibration_frames = max(context_frames, chunk_size)` (the decoder's
calibration, not the chunk boundary), and once passed verbatim as
`chunk_size=chunk_size` into the `stream_kwargs` dict handed to
`fast_generate_streaming`.

`fast_generate_streaming` (`streaming.py`) is where chunks are actually cut.
There `chunk_size: int = 12` is likewise never rebound (zero writers) and is
read **exactly once in the entire function**, as the single chunk-boundary test

    if len(chunk_buffer) >= chunk_size:

inside the token loop. Every chunk of a call is cut against that one unchanging
int, so chunk 0 is the same size as chunk 7 by construction. The function's
docstring says as much ("Yields (codec_chunk, timing_info) tuples every
chunk_size steps. The final chunk may be shorter"): only the LAST chunk varies,
and only by running out of tokens.

### 1.3 The three escape routes the brief named, each closed

- **A generator argument that changes between chunks.** Neither signature has
  one: no parameter is `Callable`, a list, a sequence or a schedule; neither has
  `*args` or `**kwargs`. The only non-scalar parameter is `voice_clone_prompt`.
- **A callback.** None exists on either function.
- **A token-budget schedule.** None exists; the only budgets are
  `max_new_tokens` / `min_new_tokens`, which bound the call, not a chunk.

A fourth route, not in the brief and worth closing because it is the one way a
"per-call constant" could still be varied per chunk: **`.send()`**. All three
yields across the two generators (two in `fast_generate_streaming`, one in
`generate_voice_clone_streaming`) are **bare `yield` statements whose value is
discarded** -- the AST walk counts `bare=3, consumed=0` -- so there is no
`send()` channel by which a caller could feed a new size back in mid-stream.

### 1.4 The zero was checked twice, because it agreed with the hypothesis

"Zero writers" is a zero that CONFIRMED what this reading set out to find, which
is the kind this project has been wrong about repeatedly. The AST walk's writer
check inspected `Name` nodes in `Store` context only, and would have MISSED a
rebinding through a subscript -- `stream_kwargs["chunk_size"] = ...` -- or
through `locals()`/`setattr`/`exec`. A second route therefore listed every raw
occurrence of the string `chunk_size` in both files: 11 in `model.py` and 7 in
`streaming.py`, and all 18 are accounted for as signature defaults (6),
docstring prose (5), `min_calibration_frames` (3), the verbatim pass-through (3)
and the boundary test (2) -- **no quoted key, no subscript write**. A third
query for `locals()`, `globals()`, `setattr`, `exec(`, `eval(`, `__dict__`,
`functools.partial` and `.send(` across both files returns nothing. The zero
holds under both routes.

### 1.5 The finding, and where it stops

**`chunk_size` is a per-call constant. The ramp (first chunk 4 or 6, the rest at
8) is unreachable as a flag, and step 1 therefore gates step 2 shut.** Per the
brief this is where the work stops and is recorded: the two-call alternative
("a first clause cut short at the brain's boundary") is explicitly not this
box's and was not designed, costed or benched here.

One route IS available and is recorded for the planning session without being
built: a **vendor patch**, which is this repo's established practice for this
engine (`deploy/tts-qwen3-vc/openai_server-timing.patch`, and task 78's
`deploy/tts-standin/b1-context-frames-and-stamps.patch`, which patched this very
`model.py` behind an env knob defaulting to byte-identical behaviour). The ramp
is a one-expression change at `fast_generate_streaming`'s single boundary test
-- a first-chunk size used while `chunk_count == 0` -- plus a parameter threaded
from `voice_cfg`. That is a build, not a flag, and it is a brief for the planning
session to decide on, not a finding this task may act on.

## 2. The bench: NOT RUN, gated shut by step 1

The pre-registered threshold was committed to this file **before any numbers
existed**, as the brief requires, and it is recorded here unexercised rather
than quietly dropped:

> **Pre-registration (written before the run):** ship the ramp only if the
> first-byte median falls at least 100 ms AND underruns are 0 over the arm.

**No run happened, so the threshold was neither met nor missed and this file
claims no pass.** A threshold that is never put to a run is not evidence, in the
same way that 300's repeat clause passing by construction against a
deterministic service was not evidence: the honest record is that it stands
unexercised. Had it run, "underruns 0" would have carried the arm's n beside it
(the brief's floor was n>=50 clauses per arm); no such n exists here either.

The before-picture is unchanged and was not re-derived: results 291's 7 part
holds that flat `chunk_size` 4 saved 209 ms and was reverted on this box earlier
today because the buffer cushion fell to +33.7 ms and two clauses underran that
did not at 8. **The live voice file still reads `chunk_size: 8`** for
`ref_voice`, read read-only from `~/.local/state/hexapod/tts-voices/voices.json`
at 21:0xZ. The global knob was not re-flipped and no bench session ran, so this
task consumed no synthesis on the robot's voice.

## 3. The lock count

### 3.1 The window actually read, and the population

Instrument: `tts.lock_acquired`'s `lock_wait_ms` in
`~/.local/state/hexapod/log/tts-qwen3-vc.log`, a single unrotated file whose
`tts.lock_acquired` lines run **2026-09-23T08:39:12.374Z .. 2026-10-29T20:59:39.077Z**.
Counter: `bench/304/lock_count.py` (a tool, because this read was taken four
times). Command, in the same call as the figures below:

    python3 -I bench/304/lock_count.py \
      ~/.local/state/hexapod/log/tts-qwen3-vc.log 2026-10-26T05:15:00Z [--contended]

**The brief's window (since 2026-10-26T05:15:00Z) is the one read, and it has
moved since the brief was written:** it now contains Ryan's live conversation of
20:27-20:59Z, which did not exist at 20:30Z when the brief was authored. The
window's last request is 20:59:39.077Z. The container-lifetime window (since
2026-10-22T08:20:22Z) is reported beside it because results 299's figures are
over that population and the two must be reconcilable.

**His turns are not separable on this box, so the population is ALL REQUESTS and
this section says so.** A field census over the whole log confirms it rather
than taking the brief's word: the line kinds are `tts.accepted` (4,376),
`tts.lock_acquired` (4,376), `tts.chunk` (28,876), `tts.finished` (4,376),
`tts.error` (2), `tts.core`/`tts.model` (288 each), and the fields carried are
`rid`, `at`, `voice`, `chars`, `speed`, `lock_wait_ms`, `since_accept_ms` and
the per-chunk set. **There is no reply, turn, run or session id anywhere in the
file**, so no filter for his turns exists here and none is claimed.

### 3.2 The reader agrees with results 299 before any of it is believed

Over the container's lifetime this reader finds p50 **0.051 ms**, **4** requests
over 10 ms and a maximum of **1,031.2 ms** -- against results 299's p50 0.05 ms,
4 over 10 ms, and max 1,031.2 ms. The denominator differs as it should: 299 read
**752** requests and this reader finds **834**, the 82 extra being the traffic
since 299 was written, his 20:27-20:59Z turns among them. A checker whose count
disagreed with what is known to be there would be worth nothing; this one
agrees on every figure the two share.

### 3.3 The count, with its denominator

| window | requests | waits >10 ms | all waits p50 | waiters: median / max |
|---|---|---|---|---|
| brief's, since 2026-10-26T05:15:00Z | **431** | **1** (0.23%) | 0.048 ms | 410.1 / 410.1 ms |
| container's, since 2026-10-22T08:20:22Z | **834** | **4** (0.48%) | 0.051 ms | 719.1 / 1,031.2 ms |

The four waiters over the container's life waited 334.5, 410.1, 1,028.0 and
1,031.2 ms: **2.80 s of waiting in total, over seven days.**

### 3.4 A wait of 0 on a request that never contended is not evidence

The 0.048 ms median above is drawn almost entirely from requests that arrived to
an idle lock, and says nothing about what the lock costs. The population that
answers the question is the **contended** requests -- those whose `tts.accepted`
stamp falls before the previous holder's `tts.finished`. Splitting on that:

| window | contended | uncontended | contended wait p50 / max | uncontended wait p50 / max |
|---|---|---|---|---|
| brief's | **1** of 431 (0.23%) | 430 | 410.1 / 410.1 ms | 0.048 / **0.191** ms |
| container's | **4** of 834 (0.48%) | 830 | 719.1 / 1,031.2 ms | 0.051 / **0.191** ms |

**The split is total and there is no middle ground.** Every contended request
waited over 10 ms (4 of 4); no uncontended request did (0 of 830), and the
largest uncontended wait in seven days is 0.191 ms against the smallest
contended one of 334.5 ms. The lock is free, or it costs most of a second.

The mechanism is confirmed by the magnitude: the contended requests' waits
(median 719.1 ms, max 1,031.2 ms) match the holder's REMAINING synthesis at the
waiter's arrival, computed independently from the stamps (median 0.72 s, max
1.03 s). Those two quantities share this logger and this clock, so their
agreement corroborates the MECHANISM -- the waiter pays the holder's whole
remaining synthesis, exactly as results 299's piece (b) read it -- and is not
independent evidence about the clock itself.

### 3.5 Whether the holder was the same reply or a previous one: not readable here

The brief asks for this by "the rid sequence", and the rid sequence cannot
answer it. `rid` is an 8-hex per-request token with no reply grouping, and
section 3.1's census finds no reply id in the file. The available proxy is the
gap between the waiter's and the holder's `tts.accepted` stamps: for all four
waiters the holder was accepted **2.09 to 3.21 s earlier** (median 2.94 s), and
none within 2 s. That is consistent with EITHER reading -- a successive clause
of one reply whose predecessor took 3.45 s to synthesise, or a new reply
arriving over an old one -- so it discriminates nothing and is labelled a proxy
in the tool's own output. **The discriminator lives on gx10-1**, whose brain-side
ledger carries the reply and run id for each TTS request; a brief wanting this
split must read it there, not here.

### 3.6 Is a brief for the boundary owed?

The reading is recorded; the decision is the planning session's. What the
numbers support: the mechanism is **real and confirmed twice** (299 and here),
and when it fires it costs most of a second on the one request where latency is
most visible -- his next turn's first byte. What they also support: it fires on
**0.48% of requests, 2.80 s in seven days**, which is a thin return for work at
the service boundary.

One asymmetry belongs in that decision and cuts toward the brief being owed:
because the population is all requests, **0.48% understates the rate on the
turns that matter**. Contention requires a request to arrive while the robot is
still speaking, which is structurally the barge-in case -- Ryan interrupting --
and the denominator here is diluted by warmup, bench and single-clause traffic
that cannot contend by construction. The rate ON HIS BARGE-INS is not computable
on this box for the reason in section 3.5.

## 4. Publish: NOT RUN, and held for two independent reasons

**Step 4 is conditional on step 2 passing, and step 2 did not run.** On the
brief's own terms the publish is therefore not reached: `chunk_size` stays 8,
the live voice file was read read-only and **not edited**, and no per-voice ramp
field was written.

**Independently, the restart would have been held anyway.** `tts-qwen3-vc.service`
is this box's own unit and a restart of it is permitted, but it is the robot's
VOICE, and Ryan is mid-conversation: a read on gx10-1 at 21:02:16Z records 12
turns at `source='voice'` from 20:27:30.959Z to 20:59:37.283Z, and this box's own
TTS log corroborates it from the other side -- its last request is
20:59:39.077Z, two seconds after his last turn. Restarting through that takes
the robot mute to him without warning. The brief's section 12 audit row was
**not moved**, because no bench passed and nothing went live.

Nothing played through the robot, the mic was never unmuted, no STT key was
printed, no live unit other than this box's TTS was touched (and that one only
read), and no store was created on gx10-2.

## 5. Receipt

