# Task 97 results: the four intermittent tests (gx10-1)

Box: **gx10-1**. Brief: `docs/tasks/97-four-intermittents.md`.

Part C (the crop intermittent, solved) is recorded in
`bench/97/gx10-1/97c-measurements.txt`, `97c-gpu-1hz.log` and
`97c-tests-seen-to-fail.txt`, and in the handoff entry of 2026-09-24 21:10Z.
This file is **Part C.2**: the other three, re-read against the mechanism
Part C established.

---

## Part C.2: the other three intermittents (2026-09-24 21:50Z - 22:35Z)

Raw data and scripts: `bench/97/gx10-1/97c2-*`. Every run in every table
carries the box's condition at the time (a 3 x 16 MB pre-faulted memcpy in
GB/s and `nvidia-smi utilization.gpu,power.draw`, Part C's instruments,
re-implemented in `97c2-drive3.py` with the buffers allocated once so the
instrument itself never asks the kernel for fresh anonymous pages).

### The verdict, in one line each

| test | verdict |
|---|---|
| `tests/test_prefix_warm.py::test_the_deferred_warm_is_issued_once_when_the_last_chunk_is_out` | **NOT the crop mechanism.** A wait-on-the-wrong-event race, reproduced 12 times in 3,000. The mechanism widens the window ~5x but does not cause it. Fixed. |
| `tests/body/test_shell_wsclient.py::test_the_link_talks_to_a_real_server_end_to_end` | **NOT the crop mechanism.** The same race across two threads, reproduced 16 times in 300, and present at 3.1 % in the cleanest condition measured. Fixed. |
| `tests/contract/test_voice_protocol_v1.py::test_the_flush_hook_speaks_the_clause_the_cutter_is_holding` | **NOT the crop mechanism, and flat against it.** The same race across two events on the server loop, reproduced 12 times in 3,000, rate unchanged by bandwidth or GPU power. Fixed. |

**All three are one defect, and it is neither of the two hypotheses on the
table.** It is not leaked state between tests (Part A.2), and it is not
Part C's DRAM-bandwidth mechanism. In each test a bounded poll loop waits on
**one** event and the line after it asserts a **different** one, and the two
events are produced by different threads, tasks or statements. Every failure
this investigation reproduced -- 40 of them across the three tests -- landed
on an assertion the loop above it was not watching, and never on the one it
was.

### 1. `test_the_deferred_warm_is_issued_once_when_the_last_chunk_is_out`

Timing-sensitive: yes, a bounded poll (200 x 5 ms = 1.0 s).

The loop broke as soon as `gateway.requests` was non-empty, which is the
moment `stream_turn` is **called**. `brain.warm` is assigned in
`warm_prefix`'s `finally` (`brain/src/brain/app.py:2519`), several statements
and one `asyncio.wait` later -- `VoiceAdmission.run_warm`
(`voice_admission.py:54`) spawns `_issue` as its own **task**. So the test
could read `brain.warm` while it was still the DEFERRED dict, whose `ok` is
False.

Every one of the 12 reproduced failures is
`test_prefix_warm.py:682 assert brain.warm["ok"] is True`. None is
`len(gateway.requests) == 1`, the assertion the loop actually waited for.

Pre-fix, `bench/97/gx10-1/97c2-warmBIG.tsv` (n = 3,000, one Python process,
30 ms between runs):

| band (memcpy at the run's start) | n | fail | rate |
|---|---:|---:|---:|
| < 22 GB/s | 768 | 7 | 0.91 % |
| 22 - 25 GB/s | 1,149 | 3 | 0.26 % |
| >= 25 GB/s | 1,083 | 2 | 0.18 % |
| GPU power >= 30 W (decoding) | 734 | 8 | 1.09 % |
| GPU power < 30 W (coasting) | 2,266 | 4 | 0.18 % |
| **total** | **3,000** | **12** | **0.40 %** |

So Part C's mechanism is a real **amplifier** here -- five-fold by bandwidth,
six-fold by GPU power -- and is not the cause: 2 of the 12 fired at 25 GB/s
and above with the GPU coasting.

Post-fix, `97c2-warmPOST.tsv`: **0 of 3,000**, including 649 runs below
22 GB/s and 576 with the GPU at 30 W or more. Fisher on the low band alone
(7/768 against 0/649) is p = 0.019; on the totals, p = 0.0005.

### 2. `test_the_link_talks_to_a_real_server_end_to_end`

(The brief writes this as `tests/test_shell_wsclient.py`; the file is
`tests/body/test_shell_wsclient.py`.)

Timing-sensitive: yes -- a bounded poll (200 x 20 ms), a 100x clock, a
server-side `recv(timeout=5)` and a real loopback socket.

`link.stats.reconnects` is incremented on the **client** thread the instant
`_connect` returns, right after the 101 (`body/src/body/shell/link.py:275`).
`sessions.append` happens on the **server** thread when `websockets` invokes
the handler. The loop waited on `reconnects` and the next line asserted
`len(sessions) >= 2`.

This is the same race the comment above that loop already describes, with the
sides swapped. The 2026-09-14 fix moved the wait off `sessions` and onto
`reconnects` -- and left `assert len(sessions) >= 2` as the first assertion
after it, so the test now waited on one of the two quantities it asserts and
raced the other. **Half of a race is not a fixed race.**

All 16 reproduced failures are `test_shell_wsclient.py:203 assert
len(sessions) >= 2`.

Pre-fix, `97c2-wscPRE.tsv` (n = 300, the committed file read with
`git show HEAD:`):

| band | n | fail | rate |
|---|---:|---:|---:|
| < 22 GB/s | 107 | 10 | 9.35 % |
| 22 - 25 GB/s | 97 | 3 | 3.09 % |
| >= 25 GB/s | 96 | 3 | 3.12 % |
| GPU >= 30 W | 112 | 9 | 8.04 % |
| GPU < 30 W | 188 | 7 | 3.72 % |
| **total** | **300** | **16** | **5.33 %** |

Three-fold by bandwidth, and **3.1 % in the cleanest condition measured** --
the first failure of the night was caught at 1 in 25 with the GPU at 3 % and
19 W, memcpy 25 GB/s. A test that fails one run in twenty with the box idle
is not explained by a mechanism that needs the box busy.

Post-fix, `97c2-wscPOST.tsv`: **0 of 300** (54 runs below 22 GB/s, 42 with
the GPU at 30 W or more).

### 3. `test_the_flush_hook_speaks_the_clause_the_cutter_is_holding`

Timing-sensitive: yes -- two 2.0 s polls and a `read_until` that blocks.

The second loop waits on `session._cutter.buffer` emptying; the line after it
asserts the held clause reached `tts.requests`. Draining the cutter and the
spawned synthesis entering `StubTtsEngine.stream`
(`brain/src/brain/gateway_voice/tts.py:2238-2239`) are two events on the
server's loop.

All 12 reproduced failures are `test_voice_protocol_v1.py:1381 assert held in
[text for text, _ in tts.requests]`. **None** is `session._cutter.buffer ==
""`, the one the loop waited on.

Pre-fix, `97c2-flushBIG.tsv` (n = 3,000):

| band | n | fail | rate |
|---|---:|---:|---:|
| < 22 GB/s | 760 | 3 | 0.39 % |
| 22 - 25 GB/s | 1,084 | 5 | 0.46 % |
| >= 25 GB/s | 1,156 | 4 | 0.35 % |
| GPU >= 30 W | 705 | 1 | 0.14 % |
| GPU < 30 W | 2,295 | 11 | 0.48 % |
| **total** | **3,000** | **12** | **0.40 %** |

**Flat, and if anything inverted.** This one owes Part C's mechanism nothing
at all. Recorded as a clean negative: the mechanism is real and it does not
reach here.

Post-fix, `97c2-flushPOST.tsv`: **0 of 3,000** (643 below 22 GB/s, 580 at
30 W or more).

### Does any of them fault pages production does not? No.

Part C found the crop rig faulting 279 minor faults per capture against
production's 4.1, with 60 crops kept alive -- about 16,700 faults a run.
`ru_minflt` either side of each run here (column 6 of the TSVs):

| test | p50 | p95 | max | mean |
|---|---:|---:|---:|---:|
| prefix warm | 3 | 27 | 473 | 7.5 |
| voice flush | 1 | 5 | 897 | 2.9 |
| wsclient | 11 | 16 | 63 | 12.1 |

Single-digit pages at p50. **None of the three has the crop test's defect**,
and none of them allocates enough fresh anonymous memory in its timed region
for the kernel's zeroing to be a cost at all.

### And no budget in any of the three is narrow

| test | p50 | p95 | max | its budget | headroom at p95 |
|---|---:|---:|---:|---|---:|
| prefix warm | 12.9 ms | 15.6 ms | 53.4 ms | 1,000 ms | 64x |
| voice flush | 14.0 ms | 20.8 ms | 96.8 ms | 2,000 ms | 96x |
| wsclient | 425.9 ms | 446.7 ms | 449.0 ms | 4,000 ms of poll | 9x |

**This corrects the brief's framing of question 2.** The brief asks whether
each margin "narrows measurably under low memory bandwidth". It does not: the
margins are 9x to 96x and nothing observed came within an order of magnitude
of a budget. What low bandwidth changes is not how close a budget gets to
being exhausted; it is the **probability that two concurrent events are
observed in the wrong order**, which is a different quantity with different
arithmetic. A 3x slowdown cannot cross a 64x margin, and it does not have to.

### The fixes

Each is the Part B.1 shape -- the loop now waits on the conjunction of
everything the assertions below it read. **No retry decorator, and no budget
changed**: 200 x 5 ms, 200 x 20 ms and 2.0 s are what they were.

* `tests/test_prefix_warm.py:694` -- `if gateway.requests and
  brain.warm.get("ok") is True:`
* `tests/body/test_shell_wsclient.py:215` -- `if link.stats.reconnects >= 1
  and len(sessions) >= 2:`
* `tests/contract/test_voice_protocol_v1.py:1388-1392` -- the loop runs while
  the buffer is non-empty **or** the held clause has not reached
  `tts.requests`.

The reasoning, the measured rates and the condition dependence are in the
comment at each site, not only here.

### Must-fail receipts

`bench/97/gx10-1/97c2-tests-seen-to-fail.txt`, produced by
`97c2-mustfail.py`. Each widened wait driven against a mutation of the
production behaviour it exists to observe, to prove the conjunction did not
retire the signal and still fails inside the unchanged budget:

```
tests/test_prefix_warm.py::test_the_deferred_warm_is_issued_once_...
  control (unmutated, must PASS): passed
  M1 the release does nothing:          FAILED after 1045 ms @ :697 assert len(gateway.requests) == 1
  M2 the warm is issued and fails:      FAILED after 1053 ms @ :701 assert brain.warm["ok"] is True
tests/body/test_shell_wsclient.py::test_the_link_talks_to_a_real_server_end_to_end
  control (unmutated, must PASS): passed
  M1 the body never reconnects:         FAILED after 4074 ms @ :218 assert len(sessions) >= 2
tests/contract/test_voice_protocol_v1.py::test_the_flush_hook_speaks_the_clause_...
  control (unmutated, must PASS): passed
  M1 request_flush releases nothing:    FAILED after 2012 ms @ :1393 assert session._cutter.buffer == ""
  M2 the clause never reaches the TTS:  FAILED after 2017 ms @ :1394 assert held in [...tts.requests]
```

---

## Three corrections to the brief

**1. "Unreproduced since 91" was never evidence, and the arithmetic says so.**
The brief prescribes that phrasing as a legitimate verdict, and the handoff
records three whole-tree greens since task 91 landed at 08:12Z (6,046 at
08:14Z, 6,113 at 19:46Z, 6,130 at 21:10Z) in which none of the three recurred.
At the rates measured here a whole-tree run -- which runs each test once --
has a 6.1 % chance of showing any of the three
(1 - 0.9960 x 0.9960 x 0.9467). Three runs: 17 %. So three greens were the
*expected* outcome with all three defects fully present, and task 91's fix
explains none of them. An absence claim is only as strong as its window, and
this window was about a sixth of one sighting.

**2. Part A.1's "30 times alone" is under-powered for two of the three,
independently of the condition problem Part C found.** At 0.40 % a run, 30
solo runs have an 11 % chance of seeing the prefix-warm defect once and the
same for the flush. Part C found that a solo pass rate with no condition
recorded is not evidence; this adds that a solo pass rate with **n = 30** is
not evidence either, for an effect this size. The n is set by the effect it
must be able to see (CLAUDE.md's power rule): about 750 runs for a 95 %
chance of one sighting at 0.4 %. 30 of 30 green would have closed two of
these three as "unreproduced" twice over.

**3. The brief names the wrong path for one test**: `tests/test_shell_wsclient.py`
is `tests/body/test_shell_wsclient.py`.

## One latent hazard found in passing, not fixed

`test_the_deferred_warm_...` builds `Brain(Config(prompts_root=...))`, whose
`tier_a_url` takes the dataclass default `DEFAULT_TIER_A_URL =
"http://127.0.0.1:8000"` (`brain/src/brain/app.py:199`). The warm's
prefix-cache probe (`_prefix_cache_totals`, `app.py:2280`, via
`asyncio.to_thread`) therefore opens a **real TCP connection to loopback port
8000 on every run of this offline unit test**, with `ROW_TIME_TIMEOUT_S = 0.5`
inside a 1.0 s test budget.

Today that is harmless and was NOT the cause: nothing listens on 8000 on this
box (`ss -ltn` at 2026-09-24 21:52Z lists 11000 and not 8000; the engine
container `qwen38-flash` has been up 44 hours on host networking), so the
probe is a connection refusal in 3.0 to 3.3 ms, measured five times. But it is
a unit test whose wall-clock behaviour depends on what is listening on a port
it does not own, and if an engine is ever brought up on 8000 the probe becomes
a `/metrics` scrape of a live vLLM under load inside that 1.0 s budget. Left
as a finding rather than a fix because the right repair is a judgement call
(pin `tier_a_url=""` in the test's `Config`, which makes `_prefix_cache_totals`
return `None` without dialling, versus a suite-wide fixture that refuses
outbound sockets) and it touches more tests than this one.

### The driver is not the artefact, and the tree is green

`bench/97/gx10-1/97c2-pytest-crosscheck.txt`. The rates above come from an
in-process driver that calls the test function in a loop, so the driver itself
was checked against 45 separate `pytest` processes on the committed
(pre-fix) wsclient file, read out with `git show HEAD:`: **43 pass / 2 fail
= 4.4 %**, both at `assert len(sessions) >= 2`, against the driver's 5.33 % on
the same file. The same 45 processes on the fixed file: **45 / 0**.

Whole tree on this agent's tree, 22:25:51Z: **6,130 passed, 22 skipped, 1
xfailed in 368.78 s** -- the same count as the 21:10Z receipt. The box covered
both conditions during it (1 Hz sampler, 368 samples: memcpy min 5.1 / p50
24.5 / max 29.5 GB/s, GPU power min 14.1 / p50 15.9 / max 58.0 W; 90 samples
under 22 GB/s and 70 at 30 W or more), so the crop test's pass was not taken
on a uniformly idle GPU -- though it runs once and could still have landed in
a quiet second. This agent's own load was present throughout: the 1 Hz
sampler, a 3 x 16 MB pre-faulted memcpy costing about 2 ms a second. Peak
memory held by this agent's experiments: 64 MB (two 16 MB buffers in the
sampler and two in the driver), nothing written to the engine's NVMe beyond
the ~1 MB of TSVs under `bench/97/`.

## What is owed

Part B.2's receipt -- the whole tree green three times in three different
orders -- is the orchestrating session's to take, on a clean tree after every
agent in it has finished (CLAUDE.md: a receipt taken from a tree an agent is
writing to is a claim about no tree at all). One whole-tree run was taken from
this agent's tree as a check on its own change and is recorded as a check, not
as the receipt.

---

## Part D.2: the shuffler in the tree as `make test-orders` (2026-09-24 23:00Z - 23:45Z)

Box: gx10-1, HEAD `bd1ec6e3`. python 3.12.3, pytest 9.1.1, uv 0.12.9.
Raw output: `bench/97/gx10-1/97d2-test-orders-3orders.log` (the three-order run)
and `bench/97/gx10-1/97d2-count-check-seen-to-fail.txt` (the must-fail
receipts).

D.2 ruled that Part B.2's receipt -- the whole tree green in three different
orders -- stops being something somebody did by hand with a throwaway plugin
outside the repo and becomes a command. It is `make test-orders`.

### What landed

| path | what it is |
| --- | --- |
| `tools/pytest_order_shuffle.py` | the plugin: module-granularity shuffle, `PYTEST_ORDER_SEED`, the count receipt, and the fault injector |
| `tools/test_orders.py` | the driver `make test-orders` calls: baseline, the orders, the count check, the summary |
| `Makefile` | the `test-orders` target, `ORDERS ?= 3`, and the comment that says why |

No new dependency, no `pyproject.toml` edit, no `conftest.py` change and
nothing installed: the plugin is one stdlib file loaded with
`-p pytest_order_shuffle` off a `PYTHONPATH` the driver sets to `tools/`.
`pytest-randomly` and `pytest-random-order` are both absent and CLAUDE.md
forbids `uv sync --all-extras` on a box serving the brain.

### The design questions the brief left open, and the answers

**Three orders by default (`ORDERS=3`), seeds fresh and printed.** Three is
B.2's own number. The seeds are random per run rather than fixed, because a
fixed triple would be three particular orders re-run for ever and would stop
finding anything the day they first passed; replayability is served by
printing each seed before its run, again in the summary, and again as the
replay line `make test-orders ORDERS=1 SEEDS=<seed>`. `SEEDS="a b c"` takes
named seeds, which is the replay.

**The whole tree each time, ~6.3 minutes an order.** A subset cannot show
cross-file leakage from the files it left out, so a subset is not the receipt;
`ARGS=` narrows it for chasing one file and the output says it is not a
receipt. `COLLECT_ONLY=1` collects each order instead of running it (about a
second an order) for checking the machinery itself.

**Yes, it is in `make help`**, between `test-overlay` and `row-keys`, and the
Makefile comment follows the file's habit of saying why a target exists: it
opens with what `make test` cannot tell you.

### The collection-count check, and where it lives

The instrument is `len(items)` written to a JSON file by the plugin after it
has reordered, not a number scraped out of pytest's output (`-q` wraps its
progress and the `N passed` line is not reliably greppable from a tail). It is
enforced in two places:

* **In the plugin, at collection time.** The driver passes the unshuffled
  baseline's numbers as `PYTEST_ORDER_EXPECT=<tests>:<files>` and a mismatch
  raises `UsageError` there and then, so a bad order costs 0.4 s instead of
  6.3 minutes of green that would prove nothing.
* **In the driver, from the count file**, which also catches an order that
  wrote no count at all -- a run that says nothing must not pass by saying
  nothing.

### The three-order run, 2026-09-24 23:22:20Z to 23:41:11Z

Driven detached as a transient `--user` unit (`systemd-run --user
--unit=t97d2-orders --collect`), which is the only detachment on this box the
harness reaper cannot take (CLAUDE.md).

```
  baseline: 6160 tests in 209 files
  #  seed        exit  collected         secs     verdict
  1  396504185   1     6160 in 209       372.8    tests failed
  2  562327666   1     6160 in 209       377.4    tests failed
  3  1731617632  1     6160 in 209       379.8    tests failed
```

```
[order 1/3] seed=396504185  start 23:22:21Z  gpu 14 %, 18.33 W -> 3 %, 16.75 W
            5 failed, 6133 passed, 22 skipped, 1 xfailed in 371.89s
[order 2/3] seed=562327666  start 23:28:34Z  gpu  3 %, 16.65 W -> 4 %, 20.28 W
            5 failed, 6133 passed, 22 skipped, 1 xfailed in 376.61s
[order 3/3] seed=1731617632 start 23:34:51Z  gpu  4 %, 19.79 W -> 3 %, 17.43 W
            3 failed, 6135 passed, 22 skipped, 1 xfailed in 378.90s
```

**The collection-count check passed on all three orders** -- 6160 tests in 209
files, each matching the unshuffled baseline exactly. That is the part of this
run that is a result.

**The test failures are NOT this task's and NOT order-dependence.** All
thirteen belong to task 97 D.3's suite-wide no-outbound-sockets work, which
another agent was landing in `tests/conftest.py` and in six test files while
these orders ran. They fall in exactly two files, and the same tests in every
order, which is the opposite signature to an order-dependent failure
(`grep -c 'tests.conftest.OutboundSocketBlocked:'` and `grep '^FAILED'` on
`bench/97/gx10-1/97d2-test-orders-3orders.log`, 9 and 13):

* nine are `tests.conftest.OutboundSocketBlocked` -- the same three
  `tests/body/test_shell_http.py` tests in all three orders, each refused a
  connection to `127.0.0.2`, which that fixture does not treat as loopback;
* four are `AssertionError: the alignment ran` / `ValueError: unknown url
  type: '/tokenize'` -- the same two `tests/test_prefix_warm.py` tests in
  orders 1 and 2, from that agent's half-applied `tier_a_url=""` pin in that
  file, repaired by them before order 3, which is why order 3 read 3 failed
  and not 5.

The baseline is 6160 in 209 rather than the 6152 in 208 of the 22:25Z receipt
for the same reason: D.3's new `tests/test_no_outbound_sockets.py`.

So this run is **a drive of the target, not Part B.2's receipt**. B.2's receipt
is still the orchestrating session's to take on a tree nobody is writing to.

### An earlier drive, aborted at 23:08:25Z, and the rule it paid for

The first whole-tree drive started at 23:04:39Z with a baseline of 6152 in 208.
At 23:06:03Z, four minutes into order 1, the concurrent agent created a
throwaway test file; orders 2 and 3 would have collected 6153 in 209 and failed
the count check for a reason that had nothing to do with the shuffler. The run
was stopped rather than spend fifteen more minutes on it. Two changes came out
of it: the count check now fails at collection instead of after the run, and
both the failure message and the Makefile comment name the second cause --
**a count mismatch is either a dropped item or a test file added or removed
under the run, and `git status` tells them apart.**

### Must-fail receipts

`bench/97/gx10-1/97d2-count-check-seen-to-fail.txt`. The fault is injected with
`PYTEST_ORDER_DROP=N`, which makes the plugin discard N items after the
reorder: the silent truncation the check exists to catch.

**1. Why the check exists: a truncated collection exits 0.** The plugin driven
by hand with no expected count, so nothing refuses it:

```
control  PYTEST_ORDER_SEED=99                      7 passed in 0.59s   exit 0
dropped  PYTEST_ORDER_SEED=99 PYTEST_ORDER_DROP=3  4 passed in 0.37s   exit 0
```

Three of the seven never collected, and pytest said 0 both times.

**2. The target catches it, in five seconds, and says so.**
`make test-orders DROP=1 ORDERS=2 ARGS="tests/test_warm_sealed_tail.py
tests/test_warm_repetition.py"`: both orders `pytest exit 4`, `no tests ran in
0.18s`, `COUNT MISMATCH  17 in 2` against a baseline of `18 in 2`, and
`make: *** [Makefile:120: test-orders] Error 1`.

**3. The baseline's own guard, seen to fail.** `make test-orders ORDERS=1
ARGS="tests/there_is_no_such_file.py"` prints `FAILED: the unshuffled baseline
collection did not complete (pytest exit 4, count file missing). Nothing is
comparable without it, so no order was run.` and exits non-zero **without
running an order**.

**4. Untested end to end, recorded as untested.** The driver's third branch --
an order that writes no count file at all, because pytest died before
`pytest_collection_modifyitems` -- cannot be provoked through `make` while the
baseline runs the same argv and survives. It is driven at the function
(`_read_count` returns `None` for a missing and for a malformed file, and the
driver's verdict is then `NO COUNT FILE`, a failure) and recorded here as not
exercised through the target.

Separately, the pure ordering function was driven directly: same seed gives the
same order, different seeds different orders, `seed=None` is the collected
order, no item lost or duplicated, and each file's internal order intact; a
non-integer `PYTEST_ORDER_SEED` is refused rather than silently treated as "no
shuffle", because a typo'd seed that quietly stopped shuffling would turn the
whole receipt into three identical runs.

### Box conditions

The three orders ran with the GPU between 3 and 14 percent and 16.6 to 20.3 W
at the order boundaries -- a quiet engine, unlike the 93 to 96 percent the box
sat at both before the run began and after it ended, and unlike the order in
the 22:25Z hand receipt that ran at 93 percent. Per-order wall times were
372.8, 377.4 and 379.8 s. The other agent's own whole-tree runs were on the box
throughout, so these are not idle-box timings.
