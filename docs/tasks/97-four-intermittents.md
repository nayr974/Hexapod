# Task 97: the four intermittent tests (gx10-1)

Box: **gx10-1**. Written 2026-09-24 by the planning session from gx10-1's
restart reports of 06:18Z and 08:12Z. After tasks 94, 93 and 96 A.

## Why

Four tests failed once each in the night's whole-tree runs and passed
alone and on re-run, none reproduced: perception's crop budget (the
known one), `tests/test_prefix_warm.py::test_the_deferred_warm_is_issued_once_when_the_last_chunk_is_out`,
`tests/test_shell_wsclient.py::test_the_link_talks_to_a_real_server_end_to_end`,
and `tests/contract/test_voice_protocol_v1.py::test_the_flush_hook_speaks_the_clause_the_cutter_is_holding`.
Three of the four are in the voice or body path. Four is a pattern, and a
receipt that needs a re-run to read green is a weaker receipt than the
protocol assumes. The one structural cause known (a `_run_queue` worker
that survived cancellation and leaked past close, task 91) was fixed at
08:12Z; whether it explains any of the four is the first question.

## Part A: reproduce before theorising

A.1. Each of the four run 30 times alone (the pass rate alone), then the
whole tree run five times with `-p randomly` or the order recorded, so
the failure is either reproduced with its order or bounded as under one
in N. A failure that never recurs after 91's fix is stated as
"unreproduced since 91", not as fixed.

A.2. For each failure that reproduces: the preceding tests in that order
(the leaked state suspects: an event loop still holding a task, a socket
left open, a module-level singleton, a clock patched and not restored),
found by bisecting the order, not by reading.

## Part B: the fix, per test

B.1. A fixture that isolates the leaked state (a fresh loop, a closed
socket asserted, the singleton reset) or a test that waits on the event
it means to observe instead of a sleep. Never a retry decorator, never a
wider timeout without the reason in the docstring (the 40 s drain budget
in 84 B is the precedent for a timeout resized with its reasoning).

B.2. The whole tree three times green in three different orders as the
receipt.

## Part C: the crop intermittent, solved (added 2026-09-24 21:10Z from gx10-1's read)

C.1. Not order-dependent: solo it fails 14 of 14 while the GPU decodes at
96 percent and passes when the GPU is idle; the six earlier solo greens
were taken on an idle GPU. Mechanism: one unified pool, the GPU's
decode takes the DRAM bandwidth, and the cost is the KERNEL zeroing
about 1.1 MB of fresh anonymous pages per capture (280 minor faults;
user time invariant 0.58 to 0.60 ms, system time 0.33 to 0.78 ms);
crop p95 crosses 2.0 ms 0 times in 98 runs above 25 GB/s of CPU
bandwidth and 22 times in 70 below 22 GB/s. /proc/pressure/{cpu,memory,
io}, the load average and `free` read clean through every failure. The
280 faults are the RIG's: the test disables the worker and keeps all 60
crops alive; production drains (`_run` pops and frees), measured at 4.1
faults per capture and p95 0.56 to 0.63 ms flat against GPU load. The
robot is not at risk (cv2 path, drained, one mint per event).

C.2. RULED: (1) the xfail stays reversed; no load or bandwidth
threshold qualifier. (2) The rig matches production: the job is popped
outside the timed region; the assertion is re-seen-to-fail against the
three mutations in `bench/35/gx10-1/35d-tests-seen-to-fail.txt` since the
rig changed under them. (3) `_box_conditions()` records what moves: a
3 x 16 MB pre-faulted memcpy in GB/s, `nvidia-smi utilization.gpu`, and
the `getrusage` user/system split; the two PSI files stay as the
negative control. (4) The finding that outlives the test goes into
`docs/rules/turn-latency-invariants.md`: on gx10-1 CPU work touching
fresh anonymous memory runs up to 3x slower while the GPU decodes, no
PSI file or load average sees it, the instruments are the memcpy and
the GPU utilisation; and the box is big/LITTLE (cpu 0-4,10-14 at 2.808
GHz, cpu 5-9,15-19 at 3.9 GHz, 1.89x), so a timing test pinned to the
little cores fails on its own, and any CPU-side bench on this box names
its cores. The other three intermittents (prefix-warm, wsclient,
voice-protocol flush) are re-read against this mechanism first.

## Record

`docs/results/97-four-intermittents.md`; the isolation rule that emerges
into CLAUDE.md's test-harness bullet as a dated addition.
