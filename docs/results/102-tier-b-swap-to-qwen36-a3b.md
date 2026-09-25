# Results 102: the Tier B swap to Qwen3.6-35B-A3B

Box: **gx10-2**. The swap itself is recorded in `docs/results/99-tier-b-27b-bench.md`
Part L; this file carries Part C, the trial.

---

## Part C, first read from the 1 Hz record (2026-09-25 02:4xZ)

A read only. Nothing restarted, no request sent to any engine. Source is
`~/.local/state/hexapod/1hz/2026-09-25.tsv` (9,007–9,019 samples from 00:14:00Z),
the unit's own journal, and the TTS container's `tts.timing` lines.

### The two engine starts in the swap window, from the journal

Planning's note had one process; there were **two**, because the key fix needed
a restart. Times UTC, from `journalctl --user -u tier-b-qwen36-a3b.service`:

```
process 1  container 427031
  00:03:30  Starting
  00:04:06  "Starting to load model ... Qwen3.6-35B-A3B-NVFP4 ... 739af1e7"
  00:06:51  "Starting vLLM server on http://192.168.200.2:8004"
  00:06:53  ExecStartPost: "tier-b serving on 192.168.200.2:8004" -> Started
  00:08:09  Stopping   (the -e VLLM_API_KEY fix)
  00:08:11  Stopped

process 2  container 429979  (still running)
  00:08:11  Starting
  00:08:49  "Starting to load model ..."
  00:13:20  "Starting vLLM server on http://192.168.200.2:8004"
  00:13:21  ExecStartPost: "tier-b serving" -> Started
```

**Two corrections to the note.** Process 2's serving line is **00:13:20/00:13:21Z,
not 00:12:32**, and it did not stop at 00:13:32 — it is the process running now.
`docker inspect` gives its start as `2026-09-25T00:08:11.663Z`, matching the
unit.

**The 00:07:37Z gist landed on process 1** — the 76-second window between
00:06:53 and 00:08:09 when the engine was serving **without the API key
forwarded** (results 99 Part L). It succeeded, which is consistent: an engine
with no key accepts a request that carries one. So the first production call on
the new model was answered by the unauthenticated instance, and that is the
concrete cost of the defect rather than a hypothetical.

### Tier B busy share per hour, since 00:14:00Z

```
00h   33 of 2,759 samples busy   1.20%
01h   21 of 3,599 samples busy   0.58%
02h   27 of 2,649 samples busy   1.02%
```

Busy = `tierb_running > 0` or `tierb_waiting > 0`. Under 1.3% in every hour:
the faculties' resting cadence, not load.

### Memory and pressure

```
min MemAvailable  56.36 GiB  at 02:34:16Z
max pressure_some_avg10  0.00        (never left zero in 9,007 samples)
watchdog breaches  0
```

The engine holds **50,697 MiB** of GPU steadily.

### GPU utilisation during synthesis

Six syntheses in the record so far, all at 02:05:32–02:05:44Z, `since_accept_ms`
1,103 to 2,534. Against the 1 Hz record across one of them (`rid=325cd14c`,
accepted 02:05:42.2Z, finished 02:05:44.4Z):

```
02:05:40   gpu_util  95%    gpu_mem 50,697 MiB   memavail 57.23
02:05:41   gpu_util  24%
02:05:42   gpu_util  96%
02:05:43   gpu_util  96%
02:05:44   gpu_util   0%    (finished)
02:05:20   gpu_util   0%    (quiet, for contrast)
```

So **speech drives the GPU to 95–96% while it decodes** and the box is at 0%
between turns. `gpu_util` mean since the swap is **2.32%**, max 96%.
MemAvailable does not move across a synthesis (57.23 → 57.26), so TTS's cost is
GPU time rather than memory — which is what matters for a Tier B sharing the
pool with it.

### What this does not establish

The robot has spoken, and the 35B has answered, but **no turn-latency figure is
taken here**: these are the record's own samples, not an instrumented turn.
Whether Ryan hears the difference, and whether the mind faculties improve, are
Part C's remaining questions and need gx10-1's brain-side reads, not this file.
