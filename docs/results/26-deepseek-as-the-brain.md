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
