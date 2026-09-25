# Task 97: the four intermittent tests (gx10-1)

Box: **gx10-1**. Written 2026-09-24 by the planning session from gx10-1's
restart reports of 06:18Z and 08:12Z. After tasks 94, 93 and 96 A.

## Why

Four tests failed once each in the night's whole-tree runs and passed
alone and on re-run, none reproduced: perception's crop budget (the
known one), `tests/test_prefix_warm.py::test_the_deferred_warm_is_issued_once_when_the_last_chunk_is_out`,
`tests/body/test_shell_wsclient.py` (six tests; the path corrected 2026-09-25, and the wsclient case is six tests, not one),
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

C.3. (Corrections 2026-09-24 21:45Z, gx10-1's own, after Part C landed at
ac2efd83.) The drained rig is NOT flat under load: in the tightest
bandwidth windows (memcpy 7 to 11 GB/s) its p95 reached 1.963 ms against
the 2.0 ceiling with single captures over 3 ms, 0 crossings in about 50
such windows; the margin under load is about 1.0x, not 3.5x.
`utilization.gpu` is a WEAK instrument (91 to 96 percent both when the
engine decodes hard at 50 to 58 W and when it coasts at 18 to 21 W); the
memcpy leads, `power.draw` prints beside utilisation, and C.2's ruling is
amended to that order. "Little cores fail 3 of 3" does not reproduce
(3 of 3 pass at 1.36 to 1.56 ms); the big/LITTLE ratio depends on the
workload (ALU 1.89x, L1 copy 1.47x, the crop 2.29x, a 16 MB memcpy
barely), so the rule stands and the single number does not. "User
invariant, system triples" was the wrong framing: both move; the SPLIT
is the signature. Two tests added beyond the bench/35 mutations (which
all re-fail on the new rig): 97C-4 drives a `reduce_frame` regression
(the area-averaging fallback p95 31.4 ms, red; `bgr.copy()` reads 0.17
ms, four times FASTER, a correctness regression another test catches)
and 97C-5 closes a hole the old rig shared (a `capture` that refuses
raises nothing and would have timed sixty early returns as a pass). One
crossing self-reported: the agent ran `pgrep -f` in a status check,
self-matching; nothing killed, nothing rests on it; recorded as a
crossing. C.2's re-read of the other three intermittents is open.

## Part D: rulings after C.2 (added 2026-09-24 22:57Z)

D.1. C.2's finding: the three remaining intermittents were one defect,
a bounded poll that waits on ONE event while the assertion after it
reads ANOTHER produced by a different thread or task (40 of 40
reproduced failures landed on the unwatched assertion); the wsclient one
was the 2026-09-14 repair relocating the race onto `reconnects` while
`sessions` stayed asserted. Fixed as the wait being the conjunction of
everything the assertions below it read, no budget changed, five
mutations red inside the budgets (39e07018). Two pieces of the brief's
own evidence were never evidence: "unreproduced since 91" (a 17 percent
outcome with all three defects present) and A.1's 30 solo runs (an 11
percent chance of one sighting at 0.40 percent a run; ~750 needed).
Part C's mechanism is an amplifier on two of them and never the cause.

D.2. RULED: the module-granularity shuffler goes into the tree as
`make test-orders` (seeded from an env var, replayable, no new
dependency), with its collection-count check (every order collects the
same 6152 in 208 files) as part of the target, so B.2's receipt is a
command anyone can run.

D.3. RULED: a suite-wide no-outbound-sockets fixture, with an explicit
allowlist for the tests that deliberately open a local server (the
wsclient end-to-end and any like it), so an offline unit test can never
reach a live engine again (`test_the_deferred_warm_...` opens loopback
8000 on every run today; harmless until something listens there). The
fixture is driven once against a test built to open a socket, and the
allowlist entries each carry their reason.

## Part E: D.2 and D.3 landed (2026-09-25 00:16Z; 290dc373, 8d6fa6e5)

E.1. `make test-orders` is the B.2 receipt: three seeded module-order
runs, each green, each collecting the same 6160 in 209 files, one at GPU
94 percent. E.2. D.3's audit found the brief's one loopback-dialling test
was 57 tests across seven files making 183 connections to 127.0.0.1:8000
per whole-tree run (a bare `Config(prompts_root=...)` taking
`DEFAULT_TIER_A_URL`; the worst single test 28 connections). The guard
raises `BaseException`, because the probe it guards ends `except
Exception: return None` and an `OSError` would be swallowed by the code
it exists to catch and could never be seen to fail; an allowlist entry
is not a blanket pass (port 8000 can never be bound in a test, allowlist
or not); the fixture runs before module import, since a module-level
client dials at import; loopback is 127.0.0.0/8. Unrelated and unfixed:
`ruff check .` reports 300 pre-existing errors at HEAD, 37 under
`tests/`; if `make lint` is meant to be green it is not (its own item).

## Record

`docs/results/97-four-intermittents.md`; the isolation rule that emerges
into CLAUDE.md's test-harness bullet as a dated addition.
