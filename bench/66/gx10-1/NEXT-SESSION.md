# Next session

The robot closeout retains `first_clause_hold`, event release and the existing
Qwen3.8 Flash Next NVFP4/FP8 configuration.  Do not infer a continuous-pacing
speed or audio-quality win from Task66's offline synthetic PCM.

Outstanding work:

1. Recover the unchanged engine once, using `README.md`'s corrected command
   that creates the tmpfs record directory before `systemd-run`. The prior
   launch failed before `ExecStart` with `209/STDOUT`; it was not an engine boot
   failure. Re-run all same-call gates and retain the one-attempt/no-weakened-
   guard rule for the next session.
2. Diagnose the model container's slow anonymous-memory growth with a bounded
   no-request soak and request-count correlation.  Both watchdog stops showed
   cgroup/anonymous growth while NVIDIA driver memory stayed nearly flat.
   Preserve the 6/2/10-GiB, five-sample, 30-second watchdog policy.
3. Reconcile GX2's published two-phase harness with GX1's production isolation
   and progress contract before any live comparative window.  The current GX1
   supervisor deliberately treats the corrected runner CLI and counters as an
   unresolved integration seam.
4. If a future real private-path qualification demonstrates non-regression,
   evaluate `BRAIN_DECODE_PACING=off` with atomic one-key update, exact rollback
   to `first_clause_hold`, and post-change actual-audio verification.  No such
   authorization was earned in this closeout.
5. Keep MTP disabled until its separate correctness, memory and quality work is
   explicitly resumed.

Do not repeat the recovery boot merely to collect more evidence.  Start from
the durable recovery result, current watchdog history and the exact published
source hashes.
