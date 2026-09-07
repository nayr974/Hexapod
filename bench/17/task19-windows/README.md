# `bench/17/task19-windows/`: what gx10-2 saw during task 19's windows

One directory per window, named for the window's start in UTC. Logged by
`window_log.sh`, which waits for the start, samples at 1 Hz to the end, and then
extracts each engine's log growth across exactly that span by byte offset -- the
units use `append:` and never truncate, which is what makes offsets safe.

| File | What it is |
|---|---|
| `gpu.tsv` | `utc, util_gpu_pct, util_mem_pct, power_w, temp_c, sm_mhz` at 1 Hz |
| `procs.tsv` | `utc, pid, used_mib` -- which engine held what, per sample |
| `mem.tsv` | `utc, memfree_kb, memavail_kb, cached_kb`. **MemFree** is the one that matters on a GB10: CUDA follows it, not MemAvailable (task 04) |
| `<unit>.window.log` | that engine's log lines for the window and no others |
| `SUMMARY.md` | the counts and the ranges, with what they do and do not mean |

**The per-peer request count only works for two of the three engines.** uvicorn
(Tier B, TTS) logs `IP:port - "GET ..."` per request; NeMo-Speech.cpp logs no
peer address at all, so STT's count of lines "naming gx10-1" is always 0 and
that is a property of the engine's logging, not of the traffic. Its per-session
`[asr] mode=streaming ...` line is the evidence a session opened. Counting STT
per peer needs the socket, not the log.
