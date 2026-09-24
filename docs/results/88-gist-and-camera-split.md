
## gx10-2: Tier B's own view of the gist, 2026-09-24 06:32Z

Asked by the planning session: completion tokens, e2e and prompt tokens per
gist request since the **06:18:32Z** restart, with the 24 h before as control,
from Tier B's `:8004/metrics` and the unit's log — never the brain's store.

**The honest answer is that these two instruments cannot give it yet, for three
reasons, and one part of the question they answer exactly.**

### What they cannot do, established before any number was quoted

1. **Tier B was not restarted at the stamp.** It has run since
   **2026-09-21 17:20:32Z** (pid 4037008), so every Prometheus histogram is
   cumulative across both periods. A single scrape cannot yield a percentile
   for one of them, and no snapshot was taken at 06:18:32Z. **No p50/p90/max is
   reportable.**
2. **The unit's log has no per-request lines.** Of its 108,332 lines, 41,447
   are the periodic `Avg prompt throughput` stat; there is no
   `Added request`, no `Finished request` and no `finished_reason`.
   Per-request tokens do not exist in it. (Request bodies are not logged, and
   this task did not enable them.)
3. **The log's throughput cannot substitute, and I checked rather than
   assumed.** Integrating its tokens/s over a window where the exact counter
   delta is known (05:00Z → 06:32Z, 200 requests) overstates by
   **2.13× on prompt tokens and 1.81× on generation**:

   ```
   counter delta     prompt  62,181   generation  14,699
   log integration   prompt 132,435   generation  26,541
   ```

   Two earlier forms of that integration were wrong in ways worth recording:
   it first summed **thirteen different pids** — the log is append-only across
   Tier B lifetimes and other vLLM processes on this box — and after filtering
   to pid 4037008 it still overstates, because the "Avg throughput" line is
   emitted at irregular intervals (10 s and 50 s gaps both occur) and the
   average does not cover the gap it is multiplied by. **No token figure is
   taken from the log.**

### What is answered exactly

**No request has been cut by the token cap.**
`vllm:request_success_total{finished_reason="length"}` is **1**, and results
72 B.8 recorded it at **1** at 05:00Z — before the change. So across every
request since, including all post-change ones, **zero** finished by length
rather than stop. That is the failure the task 88 brief names, and it has not
occurred.

```
stop 4,099   length 1   abort 0   error 0   repetition 0
```

**The window is 14 minutes old and holds 17 requests.** The 1 Hz record's
`tierb_ttft_count` was **4,090** at 06:18:32Z and **4,107** at 06:32Z. Seventeen
requests is far too few for a distribution even if one were obtainable.

**Counter-based means over 05:00Z → 06:32Z** (200 requests, of which only 17
are post-change, so this is effectively the *pre*-change figure):
**prompt 310.9, generation 73.5 tokens per request** — consistent with results
72 B.8's 300.6 and 72.7, i.e. nothing has moved yet, which is what 17 of 200
should look like.

### What makes tomorrow's read clean

A full counter snapshot is stored at `bench/88/gx10-2/tierb-snapshot-20260924T063341Z.json`,
taken 06:32Z with the change already live. Subtracting it from a later scrape
gives a **clean post-change window** with no pre-change traffic in it —
prompt tokens, generation tokens, e2e sum and count, prefill and decode sums,
and every `finished_reason`. That is the read worth doing after a day of
traffic, and it needs no instrument this box does not already have.

**The prompt's shrinkage is not measurable from here either**, for the same
reason: prompt tokens are cumulative and there is no pre-change-only sample.
The snapshot fixes that for the next read.

### Commands

```
curl -s http://192.168.200.2:8004/metrics
~/.local/state/hexapod/log/tier-b-vllm.log        # periodic stats only
~/.local/state/hexapod/1hz/2026-09-24.tsv         # tierb_ttft_count, positional field 8
bench/88/gx10-2/tierb_gist_window.py              # the window arithmetic and its limits
```
