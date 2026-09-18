# Draft section for `docs/results/41-qad-checkpoint.md` — Part D, perception test

**Not written into results 41 by this run; this is the draft the brief asked for.**
Raw under `bench/41/gx10-1/partD/perception-test/`, 764 KB, nothing over 5 MB.

## The question

Arm 1 named one candidate for results 28's 24.9 tok/s not reproducing and did not
prove it: `perception-tick`, which did not exist on this box when task 28's arm ran
(2026-09-11; perception was enabled in task 33, 2026-09-13). This test stops it.

## Instrument

**Arm 1's script, invoked in place, not copied and not rewritten:**

    python3 /home/ryan/Repos/Hexapod/bench/41/gx10-1/partD/arm1/decode_bench_arm1.py \
        --runs 3 --out-dir <phase dir> --arm mtp-off --arm-source "<this test>"

Same three workloads, same prompts and caps, same `strict` contamination rule, same
"single stream with an idle brain resident, not a bare engine" qualifier. Driver:
`run_perception_test.sh` (cycle 1) and `run_cycle2.sh` (cycle 2), both carrying
`trap … EXIT INT TERM` that starts perception whatever happens. Engine **not**
restarted, stopped or re-flagged: container `b382dd599e4a` (`qwen38-flash`,
`StartedAt=2026-09-11T15:53:54.480Z`) throughout, the same instance arm 1 measured.

## The five phases

| phase | window | perception | source of the state |
|---|---|---|---|
| arm 1 | 03:13:31–03:18:11Z | ON | up since 2026-09-16 06:05:10Z |
| A | 03:47:37–03:52:41Z | ON | same instance, 1 d 21 h uptime |
| B | 03:52:55–03:57:22Z | **OFF** | `systemctl --user stop perception` **03:52:42Z**, confirmed `inactive (dead)` |
| C | 03:57:45–04:02:22Z | ON | `start` 03:57:22Z; bench began 23 s later, so C includes the TensorRT warm-up |
| D | 04:04:53–04:09:31Z | **mixed — discard as an OFF phase** | stopped 04:04:39Z; **restarted by the coordinator 04:05:46Z, 53 s into the bench**. Only the first two runs are OFF |
| E | 04:12:25–04:16:52Z | ON | continuously up since 04:05:46Z, benched after a 150 s settle |

Phase D was a second OFF phase that did not stay off. It is reported as split, by
each run's own window against `ActiveEnterTimestamp=2026-09-18 04:05:46 UTC`, and its
seven post-restart runs are counted as ON. **It is not reported as an OFF phase.**

## The three sets of numbers, with spread

| phase | perception | count | code | prose |
|---|---|---|---|---|
| arm 1 | ON | 21.159 (21.158–21.410) | 21.237 (21.093–21.438) | 21.303 (20.941–21.306) |
| **A (baseline)** | **ON** | **23.233** (23.084–23.239) | **23.087** (23.075–23.191) | **20.957** (20.842–21.082) |
| **B (stopped)** | **OFF** | **24.807** (24.509–24.835) | **23.628** (23.621–23.661) | **23.527** (23.428–23.674) |
| **C (started again)** | **ON** | **20.081** (20.059–20.161) | **21.114** (20.968–21.210) | **21.008** (20.854–21.150) |
| E (on, settled) | ON | 21.396 (21.185–21.604) | 21.256 (20.981–21.390) | 20.951 (20.924–21.041) |

p50 of 3 clean runs, min–max beside it. Completion tokens were 292 / 241 / 187 in
every phase, identical to task 28's. One run was discarded (phase A prose,
contamination); none were truncated.

## Verdict: supported in direction, insufficient in size

**1. Every perception-OFF run is faster than every perception-ON run.** Pooling all
54 runs by the state true during each run's own window:

- **OFF: n = 11, 23.428 – 24.835 tok/s, median 23.661**
- **ON : n = 43, 20.059 – 23.239 tok/s, median 21.159**
- **Runs in the ON set at or above the slowest OFF run: 0.** The two sets do not
  overlap; the gap between the fastest ON run and the slowest OFF run is 0.189 tok/s.

This holds across two independent stops (03:52:42Z, 04:04:39Z) and two starts.

**2. The sharpest single piece of evidence came from the contamination.** Phase D's
three count runs, same script, same workload, 20 s apart, with perception restarting
between run 2 and run 3:

| window | perception | tok/s |
|---|---|---|
| 04:05:15.038–04:05:27.163Z | OFF | **24.082** |
| 04:05:32.476–04:05:44.873Z | OFF | **23.554** |
| 04:05:53.191–04:06:07.454Z | **ON** (up 04:05:46Z) | **20.471** |

**3. But stopping perception does not restore results 28's number.** OFF runs against
task 28: **count −1.7 %** (median 24.509 of five OFF runs; the best three-run p50 is
24.807, −0.5 %), **code −5.0 %** (23.628), **prose −4.6 %** (23.527). So the effect is
**partial, and the partiality is per workload**: count comes back essentially all the
way, code and prose come back about two thirds of the way and stop 4.6–5.0 % short.
**A second cause is required for code and prose, and this test did not find it.**

**4. Phase C is not a failed return — it is the normal ON state, and phase A was the
outlier.** Four ON phases read 21.2 (arm 1), 23.1 (A), 21.0 (C), 21.2 (E). Three of
the four agree at ~21; A is the one that does not. What separates A is how busy the
GPU was while the engine was idle:

| phase | state | mean idle GPU util (12 samples) | idle power | pooled decode p50 |
|---|---|---:|---|---:|
| B | OFF | **2.0 %** | 14.10–15.87 W | **23.661** |
| A | ON | **3.4 %** | 14.57–15.68 W | **23.084** |
| C | ON | **9.0 %** | 15.07–21.40 W | **20.968** |
| E | ON | **13.0 %** | 16.44–19.19 W | **21.185** |

Ordered by idle utilisation the rate is monotone apart from C and E, which are within
each other's spread. **Phase A had perception running but nearly idle on the GPU, and
it behaved almost like the OFF phases.** That is consistent with the mechanism and it
removes the "something is drifting underneath all three phases" reading: what varies
is perception's own GPU duty, not an unknown third thing — though see below for what
that argument cannot carry.

## The GPU idle figure arm 1 rested the theory on

Arm 1 read **12 %, 18.6–19.1 W, 2418 MHz, "flat, not a spike"** at 03:31:40Z.

- **Stopping perception changes it**, which is the load-bearing claim: with perception
  down the twelve samples read **a flat 2 %, 14.10–14.52 W, 2405 MHz** (phase B; the
  first sample, 11 %, is the tail of the stop itself and is dropped).
- **Arm 1's characterisation of it as flat did not reproduce.** With perception up the
  figure bounces: **0–7 %** (A), **2–16 %** (C), **0–21 %** (E). Arm 1's 12 % sits
  inside that range but is not a stable level, and no phase of this test reproduced
  twelve consecutive identical samples. Whatever arm 1 sampled, it sampled 12 s of a
  quantity that moves.
- `perception-tick` GPU memory is **754 MiB** in every phase it was up, matching arm 1.
  Its CPU, measured as a `/proc/<pid>/stat` `utime+stime` delta over 10 s rather than
  as a lifetime average, was **23.7 %** of one core (phase A) and **38.4 %** (phase E).
  Arm 1's 29 % came from `ps`, which is a lifetime average; the instantaneous figure
  is in that band but is not one number.

## What could not be established

- **The residual 4.6–5.0 % on code and prose.** Perception is not all of results 28's
  gap. The second cause is unidentified and is a separate item.
- **Why count recovers fully and code and prose do not.** Not investigated.
- **A dose-response from perception's own output is absent.** Counting perception
  ledger rows inside each run's window (`SELECT count(*) FROM ledger WHERE
  source='perception' AND ts >= '<t0>' AND ts <= '<t1>'`, ISO cutoffs) and splitting
  the 43 ON runs at the median (2 rows) gives **21.159 tok/s for the quieter half and
  21.184 for the busier half — no difference.** So the cost is the tick's steady
  work, not its event publishing, and the ledger is not a usable proxy for it.
- **The GPU-utilisation dose-response is five phase-level points**, each a 12 s sample
  taken *before* its phase rather than during it. It is suggestive, not measured. The
  honest version is the run-level result in (1); the phase-level table is a
  hypothesis about phase A, not a second proof.
- **Three runs per phase is thin**, as the brief says. The strength here is not the
  three-run p50s, it is 11 OFF runs against 43 ON runs with no overlap — and even
  that is 54 runs inside 63 minutes on one box, temporally clustered, not 54
  independent samples.
- **No steady-state OFF measurement longer than 4.5 minutes** was taken, so a
  "recently stopped" transient cannot be fully excluded (it held flat for the whole
  of phase B's 4.5 min, which argues against one).

## Conditions

Engine untouched: container `b382dd599e4a` from 2026-09-11T15:53:54Z, no restart, no
re-flag, no checkpoint pull started by this test. Kernel 6.17.0-1032-nvidia, driver
580.173.02, NVIDIA GB10, engine `v0.1.dev20073+g8e685d198`, model revision
`7b719225242aacd3dbd3f9407468c2ee9a9d2594`. Ryan quiet throughout: **0 rows from
`SELECT count(*) FROM runs WHERE ts > '2026-09-18T03:40:00Z'`** at 04:19:39Z; his last
run remained `ra91af4a0714d` FINAL at 02:02:08.092Z.

**Perception at the end: `active (running)`, MainPID 931076,
`ActiveEnterTimestamp=2026-09-18 04:05:46 UTC`, writing rows — 28 rows from
`SELECT count(*) FROM ledger WHERE source='perception' AND ts >= '2026-09-18T04:16:00Z'`
at 04:19:39Z, newest `object.enter` at 04:19:26.778Z.**

Total time perception was down: **67 s + 4 min 40 s = 5 min 47 s**, in two intervals
(03:52:42–03:57:22Z and 04:04:39–04:05:46Z), both while Ryan was asleep and the robot
muted.
