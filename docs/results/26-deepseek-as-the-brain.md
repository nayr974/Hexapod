# Task 26 results: the pair as the robot's brain, with speech beside it

Brief: `docs/tasks/26-deepseek-as-the-brain.md` (76504f7).

---

## gx10-2 (node 0, the head)

### Part A.1 — the brief's two flags are mutually impossible

A.1 asked for `--gpu-memory-utilization 0.72` with `--max-model-len 131072`.
**They cannot both hold.** Attempt 1 booted cleanly — ranks met in 14 s, weights
loaded in 195.6 s — and died at KV sizing:

```
ValueError: To serve at least one request with the model's max seq len (131072),
3.79 GiB KV cache is needed, which is larger than the available KV cache memory
(2.79 GiB). Based on the available memory, the estimated maximum model length is 6920.
```

The arithmetic, from two real boots rather than a model:

| `gpu_memory_utilization` | KV pool | releases vs 0.85 |
|---|---|---|
| 0.85 | 17.87 GiB | — (served all of task 25) |
| 0.82 | ~14.39 GiB | 3.48 GiB |
| 0.80 | ~12.07 GiB | 5.80 GiB |
| 0.78 | ~9.75 GiB | 8.12 GiB |
| 0.75 | ~6.27 GiB | 11.60 GiB |
| **0.72** | **2.79 GiB** | 15.08 GiB — **failed** |

**116.0 GiB of KV per 1.00 of utilization — 1.16 GiB per 0.01.** The brief asked
to release 0.13, which is 15.1 GiB, more than the entire pool that 131072 needs.
131072 requires 3.79 GiB for a *single* request; 0.72 leaves 2.79. Short by
exactly 1.00 GiB, so the bare minimum for 131072 is ~0.729 with zero margin.

**The ruling: 0.75 / 32768**, on the principle that

> `max_model_len` comes from the brain's **measured turn**, not from the model's
> limit.

Nothing measured has ever needed the ceiling: task 25's full ten-minute c=6
screen ran at **1.0 % KV usage** of a 2.7M-token pool.

**gx10-1 then checked the turn from the code rather than the brief**, and found
the brief's own figure was stale:

| source | turn |
|---|---|
| brief's arithmetic (block 1,568) | 14,112 + 8×1,568 + 512 = **27,168** |
| the pair's **actual** block size 256 | 14,112 + 8×256 + 512 = **16,672** |

`history.py:1589` computes the history region as `max_blocks × the engine's
block size`; `BRAIN_HISTORY_MAX_BLOCKS=8`. **The 1,568 is the 27B's block size,
read from a dead engine's log still sitting on disk** — a silent stale-artefact
fallback that yields a plausible number. Both fit under 32768 (1.97× and 1.21×),
so the ruling holds either way, which is why gx10-1 launched rather than holding.

### Part A.2 — the pair at 0.75 / 32768

Relaunched on the four-step handshake. Rank 0 started 19:13:35.619Z, ranks met
in 14 s, `Application startup complete` 19:18:06.441Z — **4 min 31 s**.
`check-patch4.sh` **OK, 6 references** on both ranks, reported before health.
Readiness by a real completion at 19:19:42Z.

| | 0.85 (task 25) | **0.75 (now)** |
|---|---|---|
| Available KV cache memory | 17.87 GiB | **5.91 GiB** (rank 1: 6.42) |
| GPU KV cache size | 2,707,893 tok | **63,811 tok** |
| GPU resident, rank 0 | 103,008 MiB (100.59 GiB) | **89,564 MiB (87.46 GiB)** |
| **released** | — | **13.13 GiB** (rank 1: 14.77) |

**The ruling's "about six turns at once" does not survive contact.** 63,811
tokens is **3.8** concurrent turns at the real 16,672-token turn, 2.3 at the
stale-log figure, 1.95 at full 32768. Part D cell 3 needs 3 × 16,672 = 50,016,
which fits with ~22 % spare — but `max_num_seqs` is 12 while the pool holds under
four full turns, so **the scheduler can admit three times what the pool holds at
length**. If cell 3 shows queueing, that is where it comes from, not from the
pair being slow.

**The routing proof** (gx10-1), diffed across the readiness completion *alone*:

| HCA | xmit | rcv |
|---|---|---|
| `rocep1s0f0` | +6,758,700 B | +6,758,669 B |
| `roceP2p1s0f0` | +6,630,797 B | +6,686,939 B |

~6.7 MB on both planes for a **three-token** completion. TP decode traffic is on
the fabric, not on `enP7s7`. That mattered today specifically: the robot is
powered on, so `enP7s7` is up on *both* boxes and the fall-through would now be
**silent on both**. It was only ever loud on gx10-1, and only while the robot
was off.

**Bracketing the completion alone is what makes this evidence.** The baseline
moved across a boot that never served a token — rendezvous and the rank
handshake put real traffic on the fabric — so "the counters moved" proves only
that the ranks found each other, not that decode went there afterwards.

### Part B.1 — the two speech engines, and two Tier B couplings not one

`systemctl --user link` on both gx10-2 overlays, `daemon-reload`, then
`enable --now` TTS and STT. Tier B stays down and is **not** linked.

The brief anticipated one Tier B coupling. **There are two, and the second one
fires first:**

1. **`ExecStartPre` #4** — a 600 s wait on `${HEXAPOD_BIND_ADDR}:8004/health`.
   Made **skippable**, not deleted: `HEXAPOD_TIER_B_WAIT=0` in
   `deploy/gx10-2/box.env` skips it; **any other value, including unset, waits
   exactly as before**, so the barrier cannot be lost by omission. The wait
   itself is byte-identical behind the guard.
2. **`Requires=tier-b-vllm.service`** in `[Unit]` — a hard dependency. systemd
   refuses the start outright with `Unit tier-b-vllm.service not found`
   **before any `ExecStartPre` runs**, so the skippable barrier cannot help.
   Found by the start failing, not by reading.

The fix for (2) follows a convention this repo already sets: `tier-b-vllm.service`
ships `#Requires=tier-a-vllm.service` **commented out**, with the same reasoning
in the same words. Commented the same way, with the restore noted in place.
`After=` is left alone — ordering only, harmless when the unit is absent.

### Part B.1 — the installed page-cache fix ran, and did nothing

gx10-1 asked whether the TTS unit's own `drop-pagecache.py` still works, on the
grounds that it is the one that runs unattended. It fired, and from the unit's
own log:

```
MemFree  2.4 -> 2.4 GiB
Cached   20.3 -> 20.3 GiB
```

**Zero effect.** The reason is one line — `deploy/drop-pagecache.py:16`:

```python
paths = sys.argv[1:] or [os.path.expanduser("~/.cache/huggingface/hub")]
```

The TTS unit calls it with **no arguments**, so it drops the HF cache. But the
20.3 GiB in page cache is the **DeepSeek checkpoint at
`/var/tmp/deepseek-v4-flash-dspark-ablit`**, which the script has never heard of
— because task 25 downloaded it with `--local-dir` *deliberately outside* the HF
cache, to avoid a 155 GiB double copy that would not have fitted.

So this is not a broken fix. **It is a correct fix aimed at where the problem
used to live**, and a decision made for good reasons in task 25 moved the
problem out from under it. That is the sharpest instance yet of the day's
pattern: *the fix existed, it just was not applied to the new thing* — and here
the same worker made both the fix's premise stale and then rediscovered the
problem from scratch. The STT unit passes explicit paths and is unaffected for
the paths it names.

**Not changed.** Adding the checkpoint path to that `ExecStartPre` is a one-line
edit to the robot's production unit that nothing in this task is blocked on.
Recorded for a decision, not taken.

### Part B.2 — the three resident together

| process | GPU |
|---|---|
| `VLLM::Worker_TP0` (the pair) | 89,564 MiB — 87.46 GiB |
| `python3` (TTS) | 5,607 MiB — 5.48 GiB |
| `nemo-speech` (STT) | 1,094 MiB — 1.07 GiB |
| desktop | 439 MiB |
| **total** | **96,704 MiB — 94.44 GiB of 121 GiB** |

**TTS + STT = 6,701 MiB = 6.54 GiB against 13.13 GiB released — 6.59 GiB of the
released headroom is unused.** Host: MemFree 3.50, MemAvailable 11.48,
Cached 10.33 GiB. All three answer `/health` 200 on the fabric address —
`:8000`, `:8013`, `:18801`.

### Part B.2 — standalone TTS with the pair idle

Task 19 Part B's fixed 278-character text, three runs, pair idle (0 % util,
11.1 W). `bench/26/gx10-2/partB/tts_standalone.py`.

| run | first chunk | wall | audio | RTF (audio/wall) |
|---|---|---|---|---|
| 1 | 595.0 ms | 13.72 s | 19.36 s | 1.411 |
| 2 | 541.4 ms | 13.55 s | 19.36 s | 1.429 |
| 3 | 544.9 ms | 13.56 s | 19.36 s | 1.427 |
| **median** | **544.9 ms** | | | **1.427** |

Against task 17's **556.2 ms** and task 19 local-idle's **1.285**. First chunk is
marginally faster; the real-time factor is **11 % better**.

**Three caveats on those comparisons, none of which change the conclusion:**

- Task 17's 556.2 ms was measured on a *short* sentence over **Wi-Fi**
  (`10.0.0.46`); this is the 18.72 s text over the **fabric**. First-chunk time
  should be largely length-independent, but it is not the same measurement.
- **The audio is not the same length.** Same 278-character file, but 19.36 s
  here against task 19's 18.72 s — 14.36 characters/second against 14.85. The
  text is fixed; the *output duration* is not, so RTF comparisons carry a ~3 %
  wobble that is not the engine's speed.
- The engines now require a key (task 22): `/health` is open, `/v1/audio/speech`
  returns **401** without one. The key is read from the environment, sourced
  from `~/.config/hexapod/speech-box.env` (mode 600, gitignored) — never written
  into the script, never printed, never committed.

### A near-miss of my own making: a watchdog that outlived its container

Found while staging Part B's commit — a `FIRED` marker in `attempt1/` that
should not have existed.

```
19:02:53  attempt 1's watchdog armed on the NAME hexapod26-vllm-dspark-1;
          it resolved and CACHED container id adfa56f61b21
19:07:50  attempt 1's container died (the 0.72/131072 ValueError);
          its log stopped being written and the staleness clock kept running
19:13:35  attempt 2 started -- SAME NAME, NEW id 4be632fef9f8
19:17:51  the stale watchdog TRIPPED: log silent 600 s AND MemFree 1.47 GiB
          -- and the memory term was true because ATTEMPT 2 was loading weights
          it ran `docker stop adfa56f61b21` -> "No such container". Harmless.
19:18:06  attempt 2 finished booting, 15 seconds later.
```

**It survived on an accident.** It stopped the dead container only because it had
cached the id at arm time. Had it resolved by *name* at trip time — which is how
it finds the container in the first place — it would have found the **live pair,
mid-boot, and stopped it fifteen seconds before startup completed**. Container
names are reused across attempts; ids are not.

Two failures, and the first is the one that matters:

1. **Procedural, mine.** I did not stop attempt 1's sampler, watchdog and
   follower by PID before arming attempt 2's. Task 25's relaunches did exactly
   that at every attempt; this one skipped it. Attempt 1's sampler was *still
   running* when this was found, twenty minutes later.
2. **Design.** A watchdog whose subject has ceased to exist kept counting and
   stayed armed. Nothing about "the log has not been written for 600 s" is
   meaningful once the process writing it is gone — that is a *third* way the
   staleness term produces a wrong answer, after "a healthy worker is silent"
   and "a hung engine still talks."

Hardened in `bench/25/gx10-2/watchdog2.sh`, carried to `bench/26/`:

- once a container has been seen, **if it stops existing the watchdog exits** —
  its subject is gone, it has nothing left to protect and can only do harm;
- at trip time the armed id is **verified against the name**, and it refuses to
  fire if a newer container has taken the name.

The live watchdog was restarted on the hardened version and is in SERVING phase
on the correct id.

The real fix is still the procedural one. But this is the second time today that
a watchdog nearly destroyed the thing it was guarding — gx10-1's killed a healthy
worker, and mine came fifteen seconds from killing a healthy head — and in both
cases the trip fired on a *true* memory reading and a *meaningless* staleness
reading. The memory term has now been wrong in every way a term can be: always
true, always false, and true-but-irrelevant.

### Part D — the head's side, and the engine's own answer on acceptance

gx10-1 ran the cells; this box sampled. 57 minutes, 19:55:43Z–20:52:11Z,
3,314 rows at 1 Hz with the GPU at 2 s (`bench/26/gx10-2/partD/`).

**GPU power on the head, 1,667 samples:**

| | |
|---|---|
| idle-ish (≤20 W) | 1,230 samples — median 12.22 W |
| loaded (>20 W) | 437 samples — median **38.61 W**, max **70.99 W** |
| overall | min 11.12 W, max 70.99 W |

The 70.99 W peak sits just under task 25's 77.88 W long-prompt-prefill ceiling,
and well above the 48 W the ten-minute concurrency screen ever reached. **The
robot's turns load the head harder than six-way concurrency did**, because a
turn is prefill-heavy — the sealed prefix plus history — where the screen was
decode-heavy.

#### The engine's own acceptance figures settle the 6.00 question

gx10-1 saw `Mean acceptance length: 6.00` early and said it would "report it as a
number I do not believe and say why", on the grounds that task 25 measured
97.6 % / 76.9 % / 26.0 % acceptance across prompt types four hours earlier on
this exact checkpoint and image. It was right to distrust it. Across **all 99**
of Part D's engine-side samples:

| | acceptance length |
|---|---|
| min | 1.50 |
| **median** | **2.27** |
| mean | 2.38 |
| max | 4.56 |
| samples at the 6.00 ceiling | **0 of 99** |

The 6.00 was a short deterministic ambient reply, not the working figure. On real
turns the drafter accepts about 2.3 of 6 — consistent with task 25's prose-like
range and nothing like the ceiling.

**Two client-side and engine-side numbers beside each other is what made this
cheap.** gx10-1 had one reading; the head's log had 99. Neither of us would have
settled it alone, and the disagreement between the first reading and the
distribution is exactly what the pairing exists to expose.

### Ryan's verdict, and the state left

Ryan on task 26: **still obvious underruns, the model itself excellent.** He
wants the pause — the work moves to task 27, where gx10-1 decodes the first
clause under the existing hold, then the rest of the reply while that clause
plays, then renders the remainder with the GPU idle.

**Nothing on this box changes for task 27.** The pair stays serving at
0.75 / 32768, both speech engines stay up, the head's serving watchdog stays as
it is. This box's part is to sample.

State at handover: pair `4be632fef9f8` up 2 h; `:8000`, `:8013`, `:18801` all
200 on the fabric; watchdog in SERVING phase on the correct container id;
MemFree ~2.2 GiB, which is this configuration's normal operating point and not a
warning. `bench/27/gx10-2/` is staged with the same two instruments.
---

## gx10-1 (node 1) — Part F

### The verdict is Ryan's, and both halves of it count

> **"still obvious underruns sadly ... The model itself is *excellent*."**

That is the answer to task 26. **The model is not the problem and the voice is.**
Six spoken turns at the robot (`bench/26/gx10-1/partE/20-ryan-turns.md`,
20:29:39Z–20:45:32Z), all six reaching FINAL, none aborted — and **every one of
them underran**: p50 **2** underruns per turn, min 1, max 4, with `behind` sitting
at **70.4 % to 73.1 %** of the reply's own wall on every turn. The Pi's journal
agrees from the other end (`partE/21-pi-journal-masked.txt`): `behind_ms`
**12,384 to 55,258**, `max_gap` **1,208 to 3,892 ms**. The turn that matches his
words most exactly is #5, *"Tell me about the movie Akira"* — TTFT **3.737 s**,
first audio **5.536 s**, **64.36 s** total, **4** underruns over **3,485** chunks.

The brief asked Part F four questions. They are answered in its order.

### 1. Does TTS hold real time beside the pair's decode, at one and two concurrent replies? **No, at both**

`bench/26/gx10-1/partD/D-answer.txt`, medians of three runs per cell, task 19
Part B's instrument unchanged.

| cell | first chunk | RTF (audio/wall) | audio in wall |
|---|---|---|---|
| 1 — pair idle | **581.0 ms** | **1.2587** | 18.72 s in 14.87 s |
| 2 — one long reply | **3,770.1 ms** | **0.4280** | 18.72 s in 43.74 s |
| 3 — **two** long replies | **3,654.3 ms** | **0.4469** | 18.72 s in 40.84 s |

**RTF below 1.0 means production is slower than playback.** At 0.43 the engine
makes 18.7 s of audio in 44 s, so the speaker cannot be kept fed — which is
precisely the underrun Ryan heard, arriving through a different instrument.

Two things about that table matter more than the headline. **The pair is no
better at this than the 27B was** — 581 vs 570 ms idle, 3,770 vs 3,953 ms busy,
0.43 vs 0.44 RTF against task 19; the whole reason for trying the pair was that
it might move these, and it does not. And **the penalty saturates at one reply**:
cell 3 is not materially worse than cell 2 (3,654 vs 3,770 ms; 0.447 vs 0.428).
The cost is not proportional to load — it arrives in full the moment the GPU
decodes at all.

### 2. What first audio costs against task 19's 2.21 s — **slightly worse, not better**

| population | n | eos → first audio, p50 | tail |
|---|---|---|---|
| task 19's figure | — | 2.21 s | — |
| ten harness turns, `partD/D-answer.txt` | 10 | **2.391 s** | p95 2.878 |
| **Ryan's own turns**, `partE/20-ryan-turns.md` | 6 | **2.528 s** | p90/max **5.536** |

So the number the whole two-box arrangement was built to protect **regressed by
0.18 s at the harness and 0.32 s at the robot**, and its tail more than doubled.
TTFT is where the variance lives: p50 **0.550 s** but max **3.737 s** on the
Akira turn. Prompt tokens ran **13,026–13,963** across the six, consistent with
the 13,312-token re-sealed prefix Part C measured; the `cached` column is
**empty** on all six, which is the absent-field finding
(`bench/26/gx10-1/C-brain-on-the-pair.txt`), not a cache miss — see §5.

### 3. What the tool path did — **nothing. It was not exercised, and it is untested**

The brief asked for two tool-bearing questions (the time, the music). **They do
not appear in the window.** Ryan's six turns were all general: *"Ever s."*,
*"Here we cheer."*, *"Iichi, are you there?"*, *"We're testing a different voice
or not voice but ..."*, *"Tell me about the movie Akira."*, *"Yeah, I'm just
testing small talk."* The brain's log carries **zero tool-call mentions across
20:28–20:47Z**, while **7 tool specs were on every request** (the aligner counted
them into the sealed prefix at 19:33:04Z).

**So the tool path on this image is UNTESTED — not working, not broken.** Nothing
here supports a claim in either direction, and the reader who wants one has to
run the turn. Part C's findings about where the specs enter the prefix and how to
disable them stand (`bench/26/gx10-1/C0-brain-recon.md` §6), and are the place to
start when someone does.

### 4. The pair's headroom with speech resident

gx10-2 has already closed this from the head's side, and this box agrees with
their numbers — see **Part A.2** and **Part B.2** above. The rank-1 half, from
`bench/26/gx10-1/A-headroom-gx10-1.txt`:

| | rank 1 (gx10-1) | rank 0 (gx10-2) |
|---|---|---|
| Available KV cache memory at 0.75 / 32768 | **6.42 GiB** | 5.91 GiB |
| GPU resident | **89,566 MiB** | 89,564 MiB |
| released vs task 25's 104,694 MiB | **14.77 GiB** | 13.13 GiB |

Against that, **TTS + STT need 6.54 GiB**, and gx10-2 measured all three resident
together at **96,704 MiB of 121 GiB**. **The memory question is comfortably
answered and it was never the constraint.** More than half the released headroom
is still unused, and the pair finished Part F at **45.8 % KV usage**
(`F-state-left.txt`). Nothing in this task failed for want of GPU memory; it
failed on the speech engine's throughput while the GPU was busy.

### The next lever, recorded and **not** tried: the clause-serial schedule

The brief's contingency was "the brain finishing the reply's text before
synthesis". The stronger version — planning's wording — is **decode a clause,
hold decode while TTS renders it at 1.26×, resume**: the first-clause hold
generalised to every clause.

The arithmetic that makes it worth proposing is entirely in the table above:

- **Cell 1 shows the voice runs at RTF 1.2587 with the GPU idle** — *faster* than
  playback. A clause rendered while decode is held comes out **ahead**, and the
  lead accumulates instead of the deficit doing so.
- **Cell 3 shows the penalty saturates at one concurrent reply.** That closes the
  obvious alternative: this cannot be tuned around by capping concurrency,
  because one reply already costs the full 3.7 s / 0.43. **Serialising is the
  only lever that changes the shape rather than the magnitude.**
- **The cost is a re-issue per clause.** gx10-2's head trace over these turns
  reads prefill-heavy for a robot turn — the head peaked **71 W**, against 48 W
  in task 25's c=6 screen — so the re-issue's price is mostly prefill, on a
  prefix that is already 88.6 % cache-hit. **That price is exactly what task 27
  Part A has to measure**, and until it does, this paragraph is arithmetic and a
  proposal. **It is not a result.**

### Five things from this box that belong in the record

**The drafter's real acceptance is 2.27, not 6.00.** Mean accepted tokens per
step over **99 engine-side samples** on real turns: **2.27**, min 1.5, max 4.6 —
against the **6.00** this session saw on short ambient replies and flagged as a
number it did not believe. **The distrust was correct.** Any decode-rate
assumption — including the brief's "about three seconds for a 200-token reply",
which the clause-serial proposal leans on — must come from a **measured
200-token reply**, not from a window in which speculation happened to be nearly
free.

**The `</think>` strip was committed, tested, and not running.** The one code
change of this task (`brain/gateway_voice/tts.py`, `session.py`, six parametrised
tests) went in during Part C — and the brain process serving Part D had started
**before the edit**. The file was **2 m 45 s newer than the process** it was
supposed to be inside. Caught while verifying readiness for Part E, fixed by a
restart at **20:21:26Z**. Part D was **not** contaminated: zero think-tags in its
log, so nothing above needs re-running. The general shape is worth more than the
instance: **a change that is committed, tested, and not loaded is
indistinguishable from one that works, until something checks the process rather
than the repo.**

**The rrrobot app wedged in state `stopping`.** At **20:32:52Z** the app released
its `RobotAppLock` and then stayed in `stopping` — which is why Ryan's start-app
returned **400 three times**: stop refuses because it is already stopping, and
start refuses because an app is still present. Cleared by restarting the Pi's
daemon and re-running start-app; **running again at 20:39:10Z**, and turns 3–6
are after it. **`make robot-deploy` was deliberately not used.** Its dry run
showed it would rebuild the wheel through RRRobot's script — which bumps the
patch version in Ryan's read-only repo — and rewrite an `.env` it had itself
reported as already correct. The daemon restart is a **strict subset** that fixes
the actual fault and touches nothing else.

**Prefix caching works, is heavy, and is only visible from `/metrics`.** At Part
F the pair stood at **915,968 hits / 1,033,731 queries = 88.6 %** cumulative
(`F-state-left.txt`). `cached_tokens` is **unobservable on this image** —
`prompt_tokens_details` is `None` on every completion, including a seven-token
one — so **`/metrics` deltas are the instrument**, and any future assertion about
cache state on this image has to read them rather than the usage block.

**Ryan's six turns are the only population that matters for the verdict.** The
ten harness turns were kinder on every span (2.391 s p50 first audio, 7 underruns
over 9 joined turns) than the six he actually spoke. **The harness was not
wrong** — it measured the turns it was given. But it did not contain a
64-second Akira answer, and the voice's failure mode is length-dependent, so a
harness pass is not evidence that the robot sounds right.

### The state left on gx10-1, 2026-09-10 20:53:49Z

**Per the brief, the pair, the brain and the speech engines stay up until Ryan
says otherwise.** From `bench/26/gx10-1/F-state-left.txt`:

| | |
|---|---|
| `brain` | **active / enabled**, MainPID **909436** (restarted 20:21:26Z for the `</think>` strip) |
| `tier-a-vllm` | **inactive / disabled** — the 27B stays down |
| rank 1 container | `9c0c814f3216`, **Up 2 hours**, `--restart no` |
| pair / TTS / STT | **200 / 200 / 200** |
| `rrrobot` | **running**; **2** sockets established from `192.168.88.2` |
| MemFree / MemAvailable | 1.88 / **19.43 GiB** · disk **231 G** free |
| prefix cache · KV usage | **88.6 %** hit rate · **45.8 %** |

**The restore line**, when the 27B is wanted back:

1. `systemctl --user enable --now tier-a-vllm`;
2. `~/.config/hexapod/brain.env` back — `BRAIN_TIER_A_URL` to
   `http://127.0.0.1:8000`, `BRAIN_TIER_B_URL` to `http://192.168.200.2:8004`,
   both model names back to `tier-a` / `tier-b`, `BRAIN_TIER_B_KEY`
   **uncommented**, `BRAIN_PREFIX_BLOCK` **removed or re-pointed** (it is pinned
   to 256 for the pair and would be wrong for the 27B's 1,568);
3. `make speech-remote SPEECH_HOST=192.168.200.2`.

A verbatim backup of the pre-task-26 file is at
`~/.config/hexapod/brain.env.bak-task26-20260910T193025Z` (mode 600).

**Task 25's standing exposure paragraph applies unchanged** — see *"It is
unauthenticated on the LAN, and this time it is open indefinitely"* in
`docs/results/25-deepseek-pair.md`. The pair still has no key, this box still has
no packet filter, and Part F's instruction that it stays up until Ryan says
otherwise means **the exposure still has no end date**. It is restated here
rather than assumed carried, because a second task leaving it open is how it
stops being noticed.

---

## Addendum, 2026-09-11 — the ten-turn harness arm, recorded late

**Nothing above is changed.** This adds an arm that was measured on the day,
reported in conversation, and never written into this file. It surfaced while task
28 built its three-brain comparison table and found the figure cited in task 28's
brief — "the pair's 0.79 s" — had no source in any results file.

It has one: `bench/26/gx10-1/partD/tenturns-task26/arm-summary.md`, ten harness
turns, `bench/10/inputs.tsv`.

| span | n (clean) | p50 | p90 / p95 | min | max | n (all) | p50 (all) |
|---|---:|---:|---:|---:|---:|---:|---:|
| eos → final | 9 | 0.393 s | 0.394 | 0.368 | 0.394 | 9 | 0.393 |
| **send → first delta (TTFT)** | 9 | **0.792 s** | 0.943 | 0.693 | 0.943 | 9 | 0.792 |
| eos → first audio sent | 9 | 2.350 s | 2.844 | 2.221 | 2.844 | 10 | **2.391** |
| prompt tokens per turn | 9 | 13,200 | 13,700 | 12,183 | 13,700 | 10 | 13,200 |

- underruns: **6 over the 8 clean turns; 7 over all 9 joined turns** (per turn:
  2, 0, 0, 1, 0, 1, 1, 1, 1)
- turns reaching FINAL: **10 of 10**

**This does not contradict the 0.550 s TTFT p50 recorded above** — the two are
different populations and both are correct. The 0.550 s is **Ryan's own six spoken
turns**; the 0.792 s here is **the ten-turn harness arm**. The section above says so
in its own sentence ("across the six"); the brief's citation simply took the harness
figure and this file only ever held the other one.

The lesson is not about either number. **Twice now a measurement has been taken,
reported in conversation, and left out of the results file** — this arm in task 26,
and the whole of Part E in task 28, including the number that task's brief calls
"the number the task exists for". Both were recovered from `bench/` only because a
later task needed a table. A figure that exists only in a chat message is not
recorded.
